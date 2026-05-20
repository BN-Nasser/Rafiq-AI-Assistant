import asyncio
import json
import logging
from agents.github_agent.mcp_client import GitHubMCPClient
from agents.github_agent.safety import check_tool_call

logger = logging.getLogger(__name__)


async def _call(tool_name: str, args: dict, read_only: bool = False) -> dict:
    safety = check_tool_call(tool_name, args)
    if safety and safety.get("blocked"):
        return {"error": safety["reply"]}
    if safety and safety.get("requires_confirmation"):
        return {"requires_confirmation": True, "message": safety["message"]}

    client = GitHubMCPClient(read_only=read_only)
    try:
        await client.start()
        result = await client.call_tool(tool_name, args)
        
        # Parse the official MCP response format (content list with stringified JSON)
        if isinstance(result, dict) and "content" in result:
            for item in result["content"]:
                if item.get("type") == "text":
                    try:
                        return json.loads(item["text"])
                    except Exception:
                        return {"text": item["text"]}
        
        return result
    except Exception as e:
        logger.error("GitHub MCP call failed: %s | tool=%s args=%s", e, tool_name, args)
        return {"error": str(e)}
    finally:
        await client.stop()


async def get_me() -> dict:
    return await _call("get_me", {}, read_only=True)


async def list_repos(username: str = None, page: int = 1, per_page: int = 30) -> dict:
    if not username:
        me = await get_me()
        if isinstance(me, dict) and "login" in me:
            username = me["login"]
        else:
            # Fallback to search query if get_me fails
            return await _call("search_repositories", {"query": "is:public"}, read_only=True)
            
    return await _call("search_repositories", {"query": f"user:{username}"}, read_only=True)


async def get_file_contents(owner: str, repo: str, path: str, ref: str = None) -> dict:
    args = {"owner": owner, "repo": repo, "path": path}
    if ref:
        args["ref"] = ref
    return await _call("get_file_contents", args, read_only=True)


async def list_issues(owner: str, repo: str, state: str = "open", per_page: int = 30) -> dict:
    return await _call("list_issues", {
        "owner": owner, "repo": repo, "state": state, "perPage": per_page,
    }, read_only=True)


async def create_issue(owner: str, repo: str, title: str, body: str = None) -> dict:
    args = {"owner": owner, "repo": repo, "title": title, "method": "create"}
    if body:
        args["body"] = body
    return await _call("issue_write", args)


async def list_pull_requests(owner: str, repo: str, state: str = "open") -> dict:
    return await _call("list_pull_requests", {
        "owner": owner, "repo": repo, "state": state,
    }, read_only=True)


async def create_pull_request(owner: str, repo: str, title: str, head: str, base: str, body: str = None) -> dict:
    args = {"owner": owner, "repo": repo, "title": title, "head": head, "base": base}
    if body:
        args["body"] = body
    return await _call("create_pull_request", args)


async def get_commit(owner: str, repo: str, sha: str) -> dict:
    return await _call("get_commit", {"owner": owner, "repo": repo, "sha": sha}, read_only=True)


async def list_commits(owner: str, repo: str, sha: str = None, per_page: int = 30) -> dict:
    args = {"owner": owner, "repo": repo, "perPage": per_page}
    if sha:
        args["sha"] = sha
    return await _call("list_commits", args, read_only=True)


async def list_branches(owner: str, repo: str) -> dict:
    return await _call("list_branches", {"owner": owner, "repo": repo}, read_only=True)


async def create_branch(owner: str, repo: str, branch: str, from_branch: str = None) -> dict:
    args = {"owner": owner, "repo": repo, "branch": branch}
    if from_branch:
        args["from_branch"] = from_branch
    return await _call("create_branch", args)


async def push_files(owner: str, repo: str, branch: str, files: list[dict], message: str) -> dict:
    return await _call("push_files", {
        "owner": owner, "repo": repo, "branch": branch,
        "files": files, "message": message,
    })


async def search_code(query: str, per_page: int = 20) -> dict:
    return await _call("search_code", {"query": query, "perPage": per_page}, read_only=True)


async def search_repositories(query: str, per_page: int = 20) -> dict:
    return await _call("search_repositories", {"query": query, "perPage": per_page}, read_only=True)


async def list_notifications(per_page: int = 20) -> dict:
    return await _call("list_notifications", {"perPage": per_page}, read_only=True)


async def get_workflow_runs(owner: str, repo: str) -> dict:
    return await _call("actions_list", {
        "owner": owner, "repo": repo, "method": "list_workflow_runs",
    }, read_only=True)


async def list_code_scanning_alerts(owner: str, repo: str, state: str = "open") -> dict:
    return await _call("list_code_scanning_alerts", {
        "owner": owner, "repo": repo, "state": state,
    }, read_only=True)


async def list_dependabot_alerts(owner: str, repo: str, state: str = "open") -> dict:
    return await _call("list_dependabot_alerts", {
        "owner": owner, "repo": repo, "state": state,
    }, read_only=True)


async def get_repository_tree(owner: str, repo: str, recursive: bool = False) -> dict:
    return await _call("get_repository_tree", {
        "owner": owner, "repo": repo, "recursive": recursive,
    }, read_only=True)


async def list_discussions(owner: str, repo: str, per_page: int = 20) -> dict:
    return await _call("list_discussions", {
        "owner": owner, "repo": repo, "perPage": per_page,
    }, read_only=True)


async def list_projects(owner: str) -> dict:
    return await _call("projects_list", {
        "owner": owner, "method": "list_projects",
    }, read_only=True)


async def create_repository(name: str, private: bool = True, description: str = None) -> dict:
    args = {"name": name, "private": private, "autoInit": True}
    if description:
        args["description"] = description
    return await _call("create_repository", args)


async def merge_pull_request(owner: str, repo: str, pull_number: int, method: str = "merge") -> dict:
    return await _call("merge_pull_request", {
        "owner": owner, "repo": repo,
        "pullNumber": pull_number, "merge_method": method,
    })


async def list_available_tools() -> list[dict]:
    client = GitHubMCPClient()
    try:
        await client.start()
        return await client.list_tools()
    finally:
        await client.stop()
