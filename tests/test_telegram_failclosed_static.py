"""Static guard: Telegram handlers must fail closed on an empty allowlist.

The polling path in graph/main.py previously skipped the sender check entirely
when TELEGRAM_ALLOWED_USERS was empty (`if allowed_users:` gate), and the
webhook passed a hardcoded empty allowlist. Both are fail-open holes.
"""
import ast
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "graph" / "main.py"
WEBHOOKS = Path(__file__).resolve().parent.parent / "api" / "routes" / "webhooks.py"


def _func_source(path, func_name):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(path.read_text(encoding="utf-8"), node)
    raise AssertionError(f"{func_name} not found in {path}")


def test_handle_telegram_update_has_no_fail_open_gate():
    src = _func_source(MAIN, "handle_telegram_update")
    assert "if allowed_users:" not in src, "fail-open gate is back: empty allowlist skips the check"
    assert "not in allowed_list" in src, "sender membership check missing"


def test_polling_initializes_retry_wait():
    src = _func_source(MAIN, "start_telegram_polling")
    assert "retry_wait = 5" in src.split("while True")[0], "retry_wait must be initialized before the loop"


def test_webhook_loads_real_allowlist():
    src = _func_source(WEBHOOKS, "webhook_telegram")
    assert 'handle_telegram_update(payload, None, "")' not in src, "webhook passes a hardcoded empty allowlist"
    assert "TELEGRAM_ALLOWED_USERS" in src, "webhook must load the configured allowlist"
