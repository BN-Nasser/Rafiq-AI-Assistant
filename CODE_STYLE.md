# Code style for Rafiq

Goal: open any file and understand what the file, each class and each function does in under a minute.

## Every Python file
Start with a module docstring of four parts:

```python
"""path/to/file.py - one line: what this file is.

What it does:   2-4 lines in plain words.
Main pieces:    ClassName - role, function_name() - role.
Depends on:     the 2-3 modules it really needs.
"""
```

## Every class and public function
One-line docstring that says **what** and, if not obvious, **what it returns or changes**.
Add `Args:` / `Returns:` only when the signature is not self-explanatory.

```python
def route_after_router(state: GraphState) -> str:
    """Map the router's chosen block to the name of the next graph node."""
```

## Naming
- Graph nodes end with `_node` and take and return state (`async def chat_node(state)`).
- Agents: `agent.py` is the entry point, `core.py` is the logic, `tools/` holds helpers.
- Private helpers start with `_`.

## Rules
1. Behavior changes and readability changes never share a commit.
2. Comments explain **why**, not what the next line does.
3. One responsibility per file. Aim for under 400 lines; split only when every import can be checked.
4. No feature is removed without the owner's per-item OK.
5. UI code stays in `ui/` and `desktop_ui/`. Python never imports from them.
6. Label every claim in a report as REAL (read or run), SIMULATED, or NOT RUN.
