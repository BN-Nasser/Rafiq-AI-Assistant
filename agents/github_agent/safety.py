import logging

logger = logging.getLogger(__name__)

BLOCKED_TOOLS = frozenset([
    "delete_file",
])

CONFIRMATION_REQUIRED = frozenset([
    "create_repository",
    "fork_repository",
    "merge_pull_request",
    "push_files",
    "create_or_update_file",
    "actions_run_trigger",
    "label_write",
    "projects_write",
])

REPO_DELETION_PHRASES = [
    "delete repo", "delete repository", "remove repo", "drop repo",
    "احذف الريبو", "امسح الريبو", "احذف المستودع", "امسح المستودع",
    "delete my repo", "remove my repository",
]


def check_user_input(user_input: str) -> dict | None:
    text_l = user_input.lower()
    if any(phrase in text_l for phrase in REPO_DELETION_PHRASES):
        return {
            "blocked": True,
            "reason": "repo_deletion_requested",
            "reply": (
                "Repository deletion is permanently disabled in Rafiq. "
                "To delete a repository, go to GitHub.com > Settings > Danger Zone."
            ),
        }
    return None


def check_tool_call(tool_name: str, tool_args: dict) -> dict | None:
    if tool_name in BLOCKED_TOOLS:
        return {
            "blocked": True,
            "reason": f"tool_blocked:{tool_name}",
            "reply": f"The tool '{tool_name}' is disabled in Rafiq for safety.",
        }

    if tool_name in CONFIRMATION_REQUIRED:
        return {
            "blocked": False,
            "requires_confirmation": True,
            "message": _confirmation_message(tool_name, tool_args),
        }

    return None


def _confirmation_message(tool_name: str, args: dict) -> str:
    owner = args.get("owner", "?")
    repo = args.get("repo", "?")
    descriptions = {
        "create_repository":     f"Create new repository '{args.get('name', '?')}'",
        "fork_repository":       f"Fork {owner}/{repo}",
        "merge_pull_request":    f"Merge PR #{args.get('pullNumber', '?')} in {owner}/{repo}",
        "push_files":            f"Push {len(args.get('files', []))} file(s) to {owner}/{repo} on branch '{args.get('branch', '?')}'",
        "create_or_update_file": f"Write file '{args.get('path', '?')}' in {owner}/{repo}",
        "actions_run_trigger":   f"Trigger workflow in {owner}/{repo}",
        "label_write":           f"Modify labels in {owner}/{repo}",
        "projects_write":        f"Modify GitHub Project in {owner}",
    }
    action = descriptions.get(tool_name, tool_name)
    return f"Confirm action: {action}\nReply 'yes' or 'confirm' to proceed, or 'no' to cancel."
