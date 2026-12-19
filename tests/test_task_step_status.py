"""A status change rewrites the checkbox and the status tag, nothing else.

The runner used to rebuild the whole line from the title and the new status,
which deleted the attachments comment generate_md writes after the status tag
(and any trailing note). Executing a plan therefore threw away the files the
plan was built on.
"""
import os

import pytest

from agents.services.task_runner import engine as eng


PLAN = """---
id: task_20261219_000000
title: Attached plan
status: approved
channel: test
---

# Attached plan

## Tasks

- [ ] **1. File the report** `[pending]` <!-- attachments: [{"name": "draft.pdf", "stored_path": "/tmp/draft.pdf"}] -->
  - [ ] 1.1 Collect numbers `[pending]` <!-- attachments: [{"name": "sheet.csv"}] -->
    - [ ] 1.1.1 Check totals `[pending]`
- [ ] **2. Send it** `[pending]` keep this note
## Execution Log

| Time | Task | Status |
|-------|--------|--------|
| — | — | — |
"""


@pytest.fixture()
def plan_file(tmp_path):
    path = tmp_path / "plan.md"
    path.write_text(PLAN, encoding="utf-8")
    return str(path)


def _engine(tmp_path):
    return eng.TaskExecutionEngine(tasks_dir=str(tmp_path))


def test_main_status_change_keeps_attachments_and_note(tmp_path, plan_file):
    e = _engine(tmp_path)
    e.update_step_status(plan_file, "1", "done")
    text = open(plan_file, encoding="utf-8").read()

    assert '- [x] **1. File the report** `[done]`' in text
    assert '"name": "draft.pdf"' in text, "the attachments comment must survive"
    assert "/tmp/draft.pdf" in text
    assert "keep this note" in text
    # the other project is untouched
    assert '- [ ] **2. Send it** `[pending]` keep this note' in text


def test_subtask_status_change_keeps_its_attachment_comment(tmp_path, plan_file):
    e = _engine(tmp_path)
    e.update_step_status(plan_file, "1.1", "failed")
    text = open(plan_file, encoding="utf-8").read()

    assert '  - [ ] 1.1 Collect numbers `[failed]` <!-- attachments: [{"name": "sheet.csv"}] -->' in text
    assert '- [ ] **1. File the report** `[pending]`' in text


def test_third_level_line_has_its_own_flat_index(tmp_path, plan_file):
    """Indices count every indented line under a main task: 1.1, 1.2, ..."""
    e = _engine(tmp_path)
    e.update_step_status(plan_file, "1.2", "done")
    text = open(plan_file, encoding="utf-8").read()

    assert "    - [x] 1.1.1 Check totals `[done]`" in text
    assert '  - [ ] 1.1 Collect numbers `[pending]`' in text


def test_parse_round_trip_keeps_attachments_after_a_status_change(tmp_path, plan_file):
    e = _engine(tmp_path)
    e.update_step_status(plan_file, "1", "done")
    e.update_step_status(plan_file, "1.1", "done")

    plan = e.parse_md(plan_file)
    first = plan["tasks"][0]
    assert first["status"] == "done"
    assert first["attachments"] == [{"name": "draft.pdf", "stored_path": "/tmp/draft.pdf"}]
    assert first["subtasks"][0]["status"] == "done"
    assert first["subtasks"][0]["attachments"] == [{"name": "sheet.csv"}]


def test_no_matching_index_leaves_the_file_byte_for_byte(tmp_path, plan_file):
    e = _engine(tmp_path)
    before = open(plan_file, "rb").read()
    e.update_step_status(plan_file, "9.9", "done")
    assert open(plan_file, "rb").read() == before


def test_no_temp_file_is_left_behind(tmp_path, plan_file):
    e = _engine(tmp_path)
    e.update_step_status(plan_file, "1", "done")
    leftovers = [n for n in os.listdir(os.path.dirname(plan_file)) if n.endswith(".tmp")]
    assert leftovers == []
