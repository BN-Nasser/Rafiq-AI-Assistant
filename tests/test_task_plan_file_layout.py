"""The plan file keeps its shape: tasks under ## Tasks, log rows in the table.

append_project_to_md used to append at the end of the file, which is below the
Execution Log table, so the new project landed inside the table and the next log
row was appended under the project. These tests pin the layout.
"""
import os

import pytest

from agents.services.task_runner import engine as eng


@pytest.fixture()
def plan(tmp_path):
    e = eng.TaskExecutionEngine(tasks_dir=str(tmp_path))
    path = e.generate_md("Plan", [{"title": "First", "subtasks": [{"title": "A"}]}], "test")
    return e, path


def _lines(path):
    with open(path, encoding="utf-8") as f:
        return f.read().splitlines()


def test_appended_project_stays_above_the_log(plan):
    e, path = plan
    assert e.append_project_to_md(path, {"title": "Second", "subtasks": [{"title": "B"}]}) is True

    lines = _lines(path)
    log_at = lines.index("## Execution Log")
    second_at = next(i for i, l in enumerate(lines) if "Second" in l)
    assert second_at < log_at, "the new project must be in the task list, not the log"
    assert lines[-1].startswith("|"), "the log table must stay the last thing in the file"

    parsed = e.parse_md(path)
    assert [t["title"] for t in parsed["tasks"]] == ["1. First", "Second"]
    assert parsed["tasks"][1]["subtasks"][0]["title"] == "B"


def test_a_log_row_goes_inside_the_table_after_an_append(plan):
    e, path = plan
    e.append_project_to_md(path, {"title": "Second", "subtasks": [{"title": "B"}]})
    e._append_log(path, "First", "done")

    lines = _lines(path)
    row = next(i for i, l in enumerate(lines) if "| Done" in l)
    assert lines[row - 1].strip().startswith("|"), "the row must sit in the table"
    assert not any("Second" in l for l in lines[row:]), "no log row may land under a project"
    assert e.parse_md(path)["log"][0]["task"] == "First"


def test_second_log_row_appends_below_the_first(plan):
    e, path = plan
    e._append_log(path, "First", "running")
    e._append_log(path, "First", "done")

    lines = _lines(path)
    rows = [l for l in lines if l.startswith("|") and "Task" not in l and "---" not in l]
    assert len(rows) == 2
    assert "Running" in rows[0] and "Done" in rows[1]
    assert lines[-1] == rows[-1]


def test_the_placeholder_row_is_replaced(plan):
    e, path = plan
    e._append_log(path, "First", "done")
    assert "| — | — | — |" not in "\n".join(_lines(path))


def test_approve_sets_the_frontmatter_and_leaves_the_body_alone(plan):
    e, path = plan
    e.append_project_to_md(path, {"title": "Second", "subtasks": [{"title": "B"}]})
    before = open(path, encoding="utf-8").read()

    assert e.approve(path) is True
    after = open(path, encoding="utf-8").read()

    assert "status: approved" in after
    assert "approved_at: null" not in after
    body_before = before.split("---\n\n#", 1)[1]
    body_after = after.split("---\n\n#", 1)[1]
    assert body_before == body_after, "approving must not touch the plan body"


def test_global_status_update_ignores_body_separators(plan):
    e, path = plan
    e.append_project_to_md(path, {"title": "Second", "subtasks": [{"title": "B"}]})
    # a body line that looks like frontmatter must not be rewritten
    text = open(path, encoding="utf-8").read().replace(
        "## Execution Log", "status: not-frontmatter\n\n## Execution Log", 1
    )
    open(path, "w", encoding="utf-8").write(text)

    e._update_global_status(path, "completed")
    after = open(path, encoding="utf-8").read()
    assert after.startswith("---") and "status: completed" in after.split("---")[1]
    assert "status: not-frontmatter" in after


def test_an_interrupted_write_leaves_the_plan_untouched(plan, monkeypatch):
    e, path = plan
    before = open(path, "rb").read()

    def refuse(src, dst):
        raise OSError("read-only file system")

    monkeypatch.setattr(eng.os, "replace", refuse)
    with pytest.raises(OSError):
        e._append_log(path, "First", "done")
    assert e.append_project_to_md(path, {"title": "Second"}) is False

    assert open(path, "rb").read() == before
    leftovers = [n for n in os.listdir(os.path.dirname(path)) if n.endswith(".tmp")]
    assert leftovers == []
