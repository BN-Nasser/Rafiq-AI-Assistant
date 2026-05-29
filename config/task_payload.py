from __future__ import annotations


def normalize_task_payload(item):
    if isinstance(item, dict):
        subtasks = item.get("subtasks", []) or []
        children = []
        for sub in subtasks:
            if isinstance(sub, dict):
                children.append(normalize_task_payload(sub))
            else:
                text = str(sub).strip()
                if text:
                    children.append({"title": text, "subtasks": []})
        return {
            "title": str(item.get("title", "")).strip(),
            "subtasks": children,
            "attachments": item.get("attachments", []) if isinstance(item.get("attachments", []), list) else []
        }

    text = str(item).strip()
    return {"title": text, "subtasks": []}