import json
from utils.model_router import get_model_router
from utils.helpers import parse_json_response

from pydantic import BaseModel, Field

class RouterDecision(BaseModel):
    block: str = Field(description="The target block to route to. Options: chat, computer_use, code_execution, task_execution, task_approve, task_edit, github, daily_briefing, topic_report, deep_report, file_intelligence, email, meeting, dynamic")
    intent_detail: str = Field(description="Specific intent if applicable (eda, report, summary, qa, menu, clean, risk, task_plan), or 'null'")
    confidence: float = Field(description="Confidence score from 0.0 to 1.0")
    reason: str = Field(description="A short one sentence reason for the routing decision")

SYSTEM_PROMPT = """You are the intelligent router for 'Rafiq'. Your task is to select the correct execution block based on the user's message.

CRITICAL UX NOTE:
- The `deep_report` block triggers a heavy multi-agent flow (Scout + Report dashboards). Use it ONLY when the user explicitly wants a long-form report/investigation.
- For most questions that need up-to-date facts (news, match results, prices, today/now/latest), route to `chat`. The chat pipeline can automatically run `web_search` without showing dashboards.

You must output ONLY valid JSON.

=== Blocks / What each does ===

1) chat
Purpose: Normal Q&A, explanations, summaries, comparisons, and conversation.
Behavior: May run optional web search (via needs_search_router + web_search agent) if the question implies freshness.
Choose when:
- The user asks a question, wants an answer, or wants quick help.
- The user asks for latest news/match results/sources BUT does not explicitly ask for a “full report/dashboard”.
Avoid when:
- User wants to run commands on the machine (computer_use).
- User asks to write/run/debug code in sandbox (code_execution).
- User provides files and wants analysis (file_intelligence).

2) daily_briefing
Purpose: A dashboard-style daily update (tasks + schedule + news + overview).
Behavior: Runs briefing + email + scout + web_search + report.
Choose when:
- User asks for “daily report”, “dashboard”, “morning briefing”, “what's my agenda”, “summary of today”.
Avoid when:
- User asks a single news question (route to chat instead).

3) file_intelligence
Purpose: Analyze uploaded files (CSV/Excel/PDF/Word) with EDA, summaries, extraction, or reports.
Choose when:
- Files are attached OR an ongoing file session is active.
intent_detail suggestions: menu | eda | summary | qa | report | clean | risk | extract

4) email
Purpose: Read/compose/manage email.
Choose when:
- User asks to check inbox, send/reply/compose, search email.

5) meeting
Purpose: Summarize meetings or recordings/notes.
Choose when:
- User mentions meeting transcript/minutes/notes/recording.

6) computer_use
Purpose: Operate the local machine (terminal commands, browsing, file ops).
Choose when:
- User asks you to run commands, open apps, click/browse, check system resources.

7) code_execution
Purpose: Write/run/debug code in a sandbox.
Choose when:
- User asks to implement code, fix bugs, run scripts, execute code.

8) github
Purpose: Repo operations (review, PRs, commits, inspect code).
Choose when:
- User explicitly says GitHub/repo/PR/commit.

9) topic_report
Purpose: Focused research report on one or more specific topics.
Behavior: Triggers Scout + Report dashboards.
Choose when:
- User asks for a report on specific topics (e.g., "report about AI", "research on real estate").
- User mentions "topic report" or "research report".

10) deep_report
Purpose: Heavy “research dossier / investigation / long-form report” flow.
Behavior: Triggers Scout + Report dashboards.
Choose ONLY when:
- User explicitly asks for: “full report”, “write a report”, “deep investigation”, “dossier”.
- Use this for broader, deeper investigations than topic_report.
Avoid when:
- User just wants search/news/results → use chat.

11) dynamic
Purpose: Multi-step planning flows (if enabled) that don't fit other blocks.

12) task_execution
Purpose: Execute a structured plan of tasks (usually multi-step programming or research).
Choose when: User provides a list of tasks to be executed sequentially.

=== Decision rules (high priority) ===
1) If files are attached → file_intelligence (unless the user explicitly insists on web-only research).
2) If user asks for daily dashboard/briefing → daily_briefing.
3) If user asks for email → email. If meeting → meeting. If run commands → computer_use. If code work → code_execution.
4) If user asks for latest/news/results/sources but not a long report → chat (set intent_detail like "web_search" if helpful).
5) Reserve deep_report for explicit long-form reports/investigations.

=== Output JSON schema ===
{
    "block": "chat|daily_briefing|topic_report|deep_report|file_intelligence|email|meeting|computer_use|code_execution|task_execution|task_approve|task_edit|github|dynamic",
    "intent_detail": "string_or_null",
    "confidence": 0.0,
    "reason": "one sentence",
    "reasoning": "short explanation"
}
"""

def route(user_input: str, has_files: bool = False) -> dict:
    prompt = f"""Analyze this input and route to the best block:
Input: "{user_input}"
Has Files: {has_files}

Return ONLY valid JSON with no extra text."""
    
    llm = get_model_router().get_llm_for_task("router")
    
    try:
        messages = [
            ("system", SYSTEM_PROMPT),
            ("user", prompt)
        ]
        decision_raw = llm.invoke(messages)
        raw_content = getattr(decision_raw, "content", decision_raw)
        if isinstance(raw_content, list):
            parts = []
            for item in raw_content:
                if isinstance(item, dict):
                    parts.append(item.get("text") or item.get("content") or json.dumps(item, ensure_ascii=False))
                else:
                    parts.append(str(item))
            raw_content = "\n".join(parts)
        elif not isinstance(raw_content, str):
            raw_content = str(raw_content)
        data = parse_json_response(raw_content)
        if not isinstance(data, dict):
            # Some model providers may return list-like structures for tool/message content.
            # Fall back to chat instead of raising.
            data = {
                "block": "chat",
                "intent_detail": "null",
                "confidence": 0.3,
                "reason": "Non-dict router response - defaulting to chat",
            }
        
        # Validate and normalize
        if "block" not in data: 
            data["block"] = "chat"
        if "confidence" not in data: 
            data["confidence"] = 0.5
        if "intent_detail" not in data: 
            data["intent_detail"] = "null"
        if "reasoning" not in data: 
            data["reasoning"] = "Auto-parsed"
        
        # Convert reasoning to reason for compatibility
        if "reasoning" in data and "reason" not in data:
            data["reason"] = data["reasoning"]
        
        confidence = float(data.get("confidence", 0))
        
        # Professional smart fallback logic
        text_l = user_input.lower()
        
        # Smart routing based on confidence
        # The normal path for questions is `chat`; the chat block can still decide to web search.
        if not has_files:
            if confidence < 0.4 and data.get("block") not in ["daily_briefing", "file_intelligence"]:
                # Low confidence: prefer chat and ask clarifying questions
                data["block"] = "chat"
                data["reason"] = f"Low confidence ({confidence:.2f}) - defaulting to chat for clarification"
            elif "?" in text_l and data.get("block") == "deep_report":
                # Prevent accidental escalation to deep_report for normal Q&A
                data["block"] = "chat"
                data["reason"] = "General question - using chat (optional search inside chat block)"
        else:
            # If we HAVE files, and the confidence is low, still prefer file_intelligence
            if confidence < 0.4 and data["block"] != "file_intelligence":
                 data["block"] = "file_intelligence"
                 data["reason"] = "Low confidence but file attached - prioritizing file analysis"
            
            # If block is file_intelligence, ensure intent is 'menu' unless specified
            if data["block"] == "file_intelligence" and data["intent_detail"] == "null":
                data["intent_detail"] = "menu"
        
        # Normalize intent_detail to stable vocabulary
        data["intent_detail"] = _normalize_intent_detail(data.get("block", "chat"), data.get("intent_detail"))
        return data
    except Exception as e:
        from utils.llm import log
        log("RouterAgent", f"Routing failed: {e}", "WARNING")
        # Professional fallback: use chat for safety (deep_report is expensive and UI-heavy)
        return {
            "block": "chat",
            "intent_detail": "fallback",
            "confidence": 0.3,
            "reason": "Parsing error - defaulting to chat"
        }


def _normalize_intent_detail(block: str, intent_detail: str | None) -> str:
    """Normalize intent_detail to stable values used by the pipeline/UI."""
    if isinstance(intent_detail, list):
        # Provider-specific content chunks can surface as list values.
        intent_detail = " ".join(str(x) for x in intent_detail)
    elif intent_detail is not None and not isinstance(intent_detail, str):
        intent_detail = str(intent_detail)

    raw = (intent_detail or "null").strip().lower()
    if raw in ("", "none", "null", "n/a"):
        raw = "null"

    allowed_by_block = {
        "chat": {"null", "qa", "web_search", "greeting", "fallback"},
        "daily_briefing": {"null"},
        "topic_report": {"null"},
        "deep_report": {"null", "research_report"},
        "file_intelligence": {"menu", "eda", "summary", "qa", "report", "clean", "risk", "extract", "ml"},
        "email": {"null"},
        "meeting": {"null"},
        "computer_use": {"null"},
        "code_execution": {"null"},
        "github": {"null"},
        "dynamic": {"null"},
        "task_execution": {"null"},
        "task_approve": {"null"},
        "task_edit": {"null"},
    }

    # Common synonyms normalization
    synonyms = {
        "websearch": "web_search",
        "web search": "web_search",
        "search": "web_search",
        "latest": "web_search",
        "news": "web_search",
        "question": "qa",
        "q&a": "qa",
        "analyse": "eda",
        "analyze": "eda",
        "analysis": "eda",
    }
    raw = synonyms.get(raw, raw)

    allowed = allowed_by_block.get(block, {"null"})
    return raw if raw in allowed else ("qa" if block == "chat" and raw != "null" else "null")

