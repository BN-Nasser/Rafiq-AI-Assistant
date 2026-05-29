import json
import re
from typing import Callable, List, Tuple


def parse_edit_instructions(text: str) -> List[Tuple[str, str]]:
    """Parse multi-line edit instructions in the form:
    2: rewrite this step
    2.1 - clarify this sub-step
    """
    if not text:
        return []
    out: List[Tuple[str, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = re.match(r'^(\d+(?:\.\d+)*)\s*[:\-]\s*(.+)$', line)
        if m:
            out.append((m.group(1), m.group(2).strip()))
    return out


def _normalize_subtasks(subtasks):
    normalized = []
    for item in subtasks or []:
        if isinstance(item, dict):
            node = {
                "title": str(item.get("title", "")).strip(),
                "subtasks": _normalize_subtasks(item.get("subtasks", []) or []),
                "attachments": item.get("attachments", []) if isinstance(item.get("attachments", []), list) else [],
            }
            normalized.append(node)
        else:
            text = str(item).strip()
            if text:
                normalized.append({"title": text, "subtasks": [], "attachments": []})
    return normalized


def _get_node_by_path(subtasks, path: str):
    parts = [int(p) for p in path.split('.') if p.isdigit()]
    if not parts:
        return None

    cursor = subtasks
    node = None
    for part in parts:
        idx = part - 1
        if idx < 0 or idx >= len(cursor):
            return None
        node = cursor[idx]
        cursor = node.get("subtasks", [])
    return node


def apply_targeted_rewrite(project: dict, instruction_text: str, rewriter_fn: Callable[[str, str], str]):
    """Apply LLM rewrite only to paths mentioned in instruction_text.
    Returns (updated_project, applied_paths).
    """
    cloned = json.loads(json.dumps(project or {}))
    cloned["subtasks"] = _normalize_subtasks(cloned.get("subtasks", []) or [])

    parsed = parse_edit_instructions(instruction_text)
    applied = []
    for path, comment in parsed:
        node = _get_node_by_path(cloned.get("subtasks", []), path)
        if not node:
            continue
        old_title = str(node.get("title", "")).strip()
        if not old_title:
            continue
        new_title = rewriter_fn(old_title, comment)
        if isinstance(new_title, str) and new_title.strip():
            node["title"] = new_title.strip()
            applied.append(path)

    return cloned, applied