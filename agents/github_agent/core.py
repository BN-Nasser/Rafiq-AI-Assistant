import asyncio
import json
import logging
import time
from graph.state import GraphState
from graph.agent_types.base import build_agent_event, RUNNING, DONE, ERROR
from agents.github_agent import tools as gh
from agents.github_agent.safety import check_user_input
from utils.model_router import get_model_router

logger = logging.getLogger(__name__)

TOOL_MAP = {
    "get_me":                    gh.get_me,
    "list_repos":                gh.list_repos,
    "get_file_contents":         gh.get_file_contents,
    "list_issues":               gh.list_issues,
    "create_issue":              gh.create_issue,
    "list_pull_requests":        gh.list_pull_requests,
    "create_pull_request":       gh.create_pull_request,
    "get_commit":                gh.get_commit,
    "list_commits":              gh.list_commits,
    "list_branches":             gh.list_branches,
    "create_branch":             gh.create_branch,
    "push_files":                gh.push_files,
    "search_code":               gh.search_code,
    "search_repositories":       gh.search_repositories,
    "list_notifications":        gh.list_notifications,
    "get_workflow_runs":         gh.get_workflow_runs,
    "list_code_scanning_alerts": gh.list_code_scanning_alerts,
    "list_dependabot_alerts":    gh.list_dependabot_alerts,
    "get_repository_tree":       gh.get_repository_tree,
    "list_discussions":          gh.list_discussions,
    "list_projects":             gh.list_projects,
    "create_repository":         gh.create_repository,
    "merge_pull_request":        gh.merge_pull_request,
}

SYSTEM_PROMPT = """You are the GitHub agent inside Rafiq.
You have access to tools that interact with GitHub via the official GitHub MCP Server.

Rules:
- Use tools to answer the user's request. Do not guess repository names.
- If you need to know the user's username, call get_me first.
- For read operations, prefer the most specific tool available.
- For write operations, always state clearly what you are about to do before calling the tool.
- Never attempt to delete a repository — that operation does not exist.
- If a tool returns requires_confirmation, relay the confirmation message to the user and stop.
- Respond in the same language the user used.
"""


def github_node(state: GraphState) -> GraphState:
    """Safe sync wrapper — creates a new event loop for the thread."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(_github_node_async(state))
    finally:
        loop.close()


async def _github_node_async(state: GraphState) -> GraphState:
    start = time.time()
    _emit(state, RUNNING, "Connecting to GitHub...")

    user_input = state.get("user_input", "")

    safety = check_user_input(user_input)
    if safety and safety.get("blocked"):
        state["chat_reply"] = safety["reply"]
        _emit(state, DONE, "Done", elapsed=time.time() - start)
        return state

    llm = get_model_router().get_llm_for_task("github")
    memory_context = state.get("memory_context", "")

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]
    if memory_context:
        messages.append({"role": "system", "content": f"User context:\n{memory_context}"})
    messages.append({"role": "user", "content": user_input})

    tool_schemas = _build_tool_schemas()
    max_iterations = 6

    for _ in range(max_iterations):
        response = await asyncio.to_thread(llm.invoke, messages, tools=tool_schemas)
        tool_calls = getattr(response, "tool_calls", [])

        if not tool_calls:
            state["chat_reply"] = getattr(response, "content", str(response))
            break

        messages.append(response)

        for tc in tool_calls:
            tool_name = tc["name"]
            tool_args = tc.get("args", {})

            _emit(state, RUNNING, f"Calling {tool_name}...")

            if tool_name not in TOOL_MAP:
                result = {"error": f"Unknown tool: {tool_name}"}
            else:
                try:
                    result = await TOOL_MAP[tool_name](**tool_args)
                except Exception as e:
                    result = {"error": str(e)}
                    logger.error("Tool %s failed: %s", tool_name, e)

            if isinstance(result, dict) and result.get("requires_confirmation"):
                state["chat_reply"] = result["message"]
                state["requires_confirmation"] = True
                _emit(state, DONE, "Awaiting confirmation", elapsed=time.time() - start)
                return state

            messages.append({
                "role": "tool",
                "tool_call_id": tc.get("id", tool_name),
                "content": json.dumps(result, ensure_ascii=False, default=str),
            })

    _emit(state, DONE, "Done", elapsed=time.time() - start)
    return state


def _emit(state: GraphState, status: str, action: str, elapsed: float = 0.0):
    event = build_agent_event("github", status, action, elapsed)
    if not state.get("pipeline_log"):
        state["pipeline_log"] = []
    state["pipeline_log"].append(event)
    state["current_node"] = "github"
    state["current_action"] = action


def _build_tool_schemas() -> list[dict]:
    return [
        {"type": "function", "function": {
            "name": "get_me",
            "description": "Get the authenticated user's GitHub profile and username.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        }},
        {"type": "function", "function": {
            "name": "search_repositories",
            "description": "Search GitHub repositories.",
            "parameters": {"type": "object", "properties": {
                "query": {"type": "string", "description": "GitHub search query"},
                "per_page": {"type": "integer", "default": 20},
            }, "required": ["query"]},
        }},
        {"type": "function", "function": {
            "name": "get_file_contents",
            "description": "Get the contents of a file or directory in a repository.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "path": {"type": "string"},
                "ref": {"type": "string", "description": "Branch, tag, or commit SHA"},
            }, "required": ["owner", "repo", "path"]},
        }},
        {"type": "function", "function": {
            "name": "list_issues",
            "description": "List issues in a repository.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "state": {"type": "string", "enum": ["open", "closed", "all"], "default": "open"},
                "per_page": {"type": "integer", "default": 30},
            }, "required": ["owner", "repo"]},
        }},
        {"type": "function", "function": {
            "name": "create_issue",
            "description": "Create a new issue in a repository.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "title": {"type": "string"},
                "body": {"type": "string"},
            }, "required": ["owner", "repo", "title"]},
        }},
        {"type": "function", "function": {
            "name": "list_pull_requests",
            "description": "List pull requests in a repository.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "state": {"type": "string", "enum": ["open", "closed", "all"], "default": "open"},
            }, "required": ["owner", "repo"]},
        }},
        {"type": "function", "function": {
            "name": "create_pull_request",
            "description": "Open a new pull request.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "title": {"type": "string"},
                "head": {"type": "string", "description": "Branch containing changes"},
                "base": {"type": "string", "description": "Branch to merge into"},
                "body": {"type": "string"},
            }, "required": ["owner", "repo", "title", "head", "base"]},
        }},
        {"type": "function", "function": {
            "name": "list_commits",
            "description": "List commits in a repository.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "sha": {"type": "string", "description": "Branch or commit SHA"},
                "per_page": {"type": "integer", "default": 30},
            }, "required": ["owner", "repo"]},
        }},
        {"type": "function", "function": {
            "name": "get_commit",
            "description": "Get details of a specific commit.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "sha": {"type": "string"},
            }, "required": ["owner", "repo", "sha"]},
        }},
        {"type": "function", "function": {
            "name": "list_branches",
            "description": "List branches in a repository.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
            }, "required": ["owner", "repo"]},
        }},
        {"type": "function", "function": {
            "name": "create_branch",
            "description": "Create a new branch.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "branch": {"type": "string"},
                "from_branch": {"type": "string"},
            }, "required": ["owner", "repo", "branch"]},
        }},
        {"type": "function", "function": {
            "name": "push_files",
            "description": "Push one or more files to a repository branch.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "branch": {"type": "string"},
                "message": {"type": "string", "description": "Commit message"},
                "files": {"type": "array", "items": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "content": {"type": "string"},
                    },
                }},
            }, "required": ["owner", "repo", "branch", "message", "files"]},
        }},
        {"type": "function", "function": {
            "name": "search_code",
            "description": "Search code across GitHub repositories.",
            "parameters": {"type": "object", "properties": {
                "query": {"type": "string"},
                "per_page": {"type": "integer", "default": 20},
            }, "required": ["query"]},
        }},
        {"type": "function", "function": {
            "name": "list_notifications",
            "description": "List GitHub notifications for the authenticated user.",
            "parameters": {"type": "object", "properties": {
                "per_page": {"type": "integer", "default": 20},
            }, "required": []},
        }},
        {"type": "function", "function": {
            "name": "get_workflow_runs",
            "description": "List GitHub Actions workflow runs in a repository.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
            }, "required": ["owner", "repo"]},
        }},
        {"type": "function", "function": {
            "name": "list_code_scanning_alerts",
            "description": "List code scanning alerts in a repository.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "state": {"type": "string", "default": "open"},
            }, "required": ["owner", "repo"]},
        }},
        {"type": "function", "function": {
            "name": "list_dependabot_alerts",
            "description": "List Dependabot alerts in a repository.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "state": {"type": "string", "default": "open"},
            }, "required": ["owner", "repo"]},
        }},
        {"type": "function", "function": {
            "name": "get_repository_tree",
            "description": "Get the file tree of a repository.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "recursive": {"type": "boolean", "default": False},
            }, "required": ["owner", "repo"]},
        }},
        {"type": "function", "function": {
            "name": "list_discussions",
            "description": "List discussions in a repository.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "per_page": {"type": "integer", "default": 20},
            }, "required": ["owner", "repo"]},
        }},
        {"type": "function", "function": {
            "name": "list_projects",
            "description": "List GitHub Projects for a user or organization.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
            }, "required": ["owner"]},
        }},
        {"type": "function", "function": {
            "name": "create_repository",
            "description": "Create a new GitHub repository.",
            "parameters": {"type": "object", "properties": {
                "name": {"type": "string"},
                "private": {"type": "boolean", "default": True},
                "description": {"type": "string"},
            }, "required": ["name"]},
        }},
        {"type": "function", "function": {
            "name": "merge_pull_request",
            "description": "Merge a pull request.",
            "parameters": {"type": "object", "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "pull_number": {"type": "integer"},
                "method": {"type": "string", "enum": ["merge", "squash", "rebase"], "default": "merge"},
            }, "required": ["owner", "repo", "pull_number"]},
        }},
    ]
