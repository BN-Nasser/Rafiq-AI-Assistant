"""No log line carries the user's words, a transcript, a reply or a handle.

The app log outlives the conversation and is copied into bug reports, so a line
that prints the message text, a voice transcript, the assistant's reply or the
sender's handle leaks private content. Lengths and channel names are fine.

This walks the modules that handle messages and fails on any logging call (or
print) that interpolates one of the content names directly, or as a slice of it.
A length such as len(text) is allowed: it carries no content.
"""
import ast
from pathlib import Path

MODULES = (
    "config/routes/chat.py",
    "graph/main.py",
    "integrations/gateway/gateway.py",
    "integrations/channel_adapter.py",
    "integrations/gateway/security.py",
    "integrations/new_channels.py",
    "integrations/telegram/sender.py",
    "api/routes/webhooks.py",
    "agents/task_agent/agent.py",
    "agents/services/task_runner/engine.py",
    "agents/file_agent/tools/image_tool.py",
    "agents/file_agent/tools/audio_tool.py",
    "agents/services/task_runner/notifier.py",
)

# Variables that hold what someone said, what the assistant answered, or who
# they are.
CONTENT_NAMES = {
    "title",
    "user_input",
    "user_text",
    "text",
    "reply_text",
    "reply",
    "chat_reply",
    "sender_id",
    "chat_id",
    "handle",
    "number",
    "phone",
    "fpath",
    "file_path",
    "message",
}

LOG_METHODS = {"debug", "info", "warning", "error", "exception", "critical"}


class _Names(ast.NodeVisitor):
    """Names used by an expression, ignoring the arguments of len()."""

    def __init__(self):
        self.found = set()

    def visit_Call(self, node):
        if isinstance(node.func, ast.Name) and node.func.id == "len":
            return
        self.generic_visit(node)

    def visit_Attribute(self, node):
        # A plain attribute of a request model is not message content:
        # body.action is which action was asked for, not what was written.
        if isinstance(node.value, ast.Name):
            for child in ast.walk(node):
                if isinstance(child, ast.Name) and child is not node.value:
                    self.found.add(child.id)
            return
        self.generic_visit(node)

    def visit_Name(self, node):
        self.found.add(node.id)


def _is_log_call(node: ast.Call) -> bool:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id == "print"
    if isinstance(func, ast.Attribute):
        return func.attr in LOG_METHODS
    return False


def _offenders(module: str):
    tree = ast.parse(Path(module).read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not _is_log_call(node):
            continue
        names = _Names()
        for arg in list(node.args) + [k.value for k in node.keywords]:
            names.visit(arg)
        leaked = sorted(names.found & CONTENT_NAMES)
        if leaked:
            found.append(f"{module}:{node.lineno}: {', '.join(leaked)}")
    return found


def test_no_message_content_is_logged():
    offenders = []
    for module in MODULES:
        offenders.extend(_offenders(module))
    assert offenders == [], "log lines carry message content:\n" + "\n".join(offenders)
