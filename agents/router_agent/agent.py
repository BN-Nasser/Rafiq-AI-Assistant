import json
from utils.model_router import get_model_router
from utils.helpers import parse_json_response

from pydantic import BaseModel, Field

class RouterDecision(BaseModel):
    block: str = Field(description="The target block to route to. Options: chat, github, computer_use, code_execution, task_execution, daily_briefing, topic_report, deep_report, file_intelligence, email, meeting, spotify, wallet, swe_runner, mcp, gamification, presentation")
    intent_detail: str = Field(description="Specific intent if applicable (eda, report, summary, qa, menu, clean, risk, task_plan), or 'null'")
    confidence: float = Field(description="Confidence score from 0.0 to 1.0")
    reason: str = Field(description="A short one sentence reason for the routing decision")

SYSTEM_PROMPT = """You are the intelligent router for 'Rafiq'. Your task is to select the correct execution block based on the user's message.

CRITICAL UX NOTE:
- The `deep_report` block triggers a heavy multi-agent flow (Scout + Report dashboards). Use it ONLY when the user explicitly wants a long-form report/investigation.
- For most questions that need up-to-date facts (news, match results, prices, today/now/latest), route to `chat`. The chat pipeline can automatically run `web_search` without showing dashboards.
- For ANY request related to GitHub (listing repos, checking issues, PRs, etc.), use the `github` block. Do NOT use `mcp` for GitHub anymore.

You must output ONLY valid JSON.

=== Blocks / What each does ===

1) chat
Purpose: Normal Q&A, explanations, summaries, and conversation.

2) github
Purpose: Full GitHub management (repos, issues, PRs, actions, gists). This is a professional agent.
RULE: If the user mentions "GitHub", "repos", "repositories", "جت هب", "ريبوز", "مشاريعي", use this.

3) daily_briefing
Purpose: A dashboard-style daily update (tasks + schedule + news + overview).

4) task_execution
Purpose: ONLY for organizing/planning multi-step workflows when user provides a numbered list of tasks.
RULE: Use ONLY when user provides an explicit numbered task list (e.g. 1. Task A, 2. Task B). Do NOT use for building/creating projects or software.

5) spotify
Purpose: Control music, play/pause, manage playlists.

6) wallet
Purpose: Check crypto balances, simulate transactions.

7) swe_runner
Purpose: Autonomous software engineering (bug fixing, testing repo-wide).

8) mcp
Purpose: Use external tools via Model Context Protocol (Notion, Google Drive, Slack, etc).
RULE: Use this for generic MCP tools. GitHub is now handled by the `github` block.

9) gamification
Purpose: View XP, levels, and achievements earned.

10) file_intelligence
Purpose: Analyze uploaded files (CSV/Excel/PDF).

11) computer_use
Purpose: Build software projects, create files/folders on disk, run terminal commands, open browsers, automate desktop tasks.
RULE: When user asks to BUILD, CREATE, or CONSTRUCT a project/system/app (e.g. "ابني لي نظام", "اعمل مشروع", "build me an app"), ALWAYS use computer_use. This agent writes real code files to disk.

12) code_execution
Purpose: Run a single code snippet or script (not full projects).

13) presentation
Purpose: Create, generate, or build presentation slides (PPTX, PDF, HTML slides).
RULE: If user asks to make a presentation, slides, عرض تقديمي, سلايدات, or anything related to presentations, ALWAYS use this block.

14) email / meeting / topic_report / deep_report
(Standard operational blocks)

=== Decision rules (high priority) ===
1) If files are attached → file_intelligence (unless the user explicitly insists on web-only research).
2) If user mentions GitHub or repositories → github.
3) If user asks for daily dashboard/briefing → daily_briefing.
4) If user asks for email → email. If meeting → meeting. If code snippet → code_execution.
5) If user asks to BUILD/CREATE a project, system, or app → computer_use (NOT task_execution).
6) If user provides a numbered task list for planning only → task_execution.
6) If user asks for latest/news/results/sources but not a long report → chat (set intent_detail like "web_search" if helpful).
7) Reserve deep_report for explicit long-form reports/investigations.

=== Output JSON schema ===
{
    "block": "chat|github|daily_briefing|topic_report|deep_report|file_intelligence|email|meeting|computer_use|code_execution|task_execution|spotify|wallet|swe_runner|mcp|gamification|presentation",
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
        
        # Normalize intent_detail to stable vocabulary
        data["intent_detail"] = _normalize_intent_detail(data.get("block", "chat"), data.get("intent_detail"))
        return data
    except Exception as e:
        from utils.llm import log
        log("RouterAgent", f"Routing failed: {e}", "WARNING")
        # Professional fallback: use chat for safety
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
        "dynamic": {"null"},
        "spotify": {"null"},
        "wallet": {"null"},
        "swe_runner": {"null"},
        "mcp": {"null"},
        "github": {"null"},
        "gamification": {"null"},
        "task_execution": {"null", "task_plan"},
        "presentation": {"null"},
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

