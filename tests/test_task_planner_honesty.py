"""The task planner must not claim a write or a run that never happened.

Four places in ui/js/task_planner.js told the user something had happened
without asking the server:

1. The autosave indicator said "Saved" after any response, including a 500.
2. The Save Changes button flashed "✅ Saved!" the same way.
3. Execute replaced the plan with "Executing Plan..." and an empty log even
   when /api/tasks/approve refused the start (it answers 404 when the plan
   file is gone), because data.job_id was then undefined and nothing polled.
4. Generating several projects said "All projects processed" and rendered the
   whole plan even when one commit failed and that project never reached the
   file.

There is no JavaScript test runner here, so these are source-shape checks on
the real file: they fail if the guards are removed. The autosave path was also
run for real in node with a stubbed fetch and DOM.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = (ROOT / "ui" / "js" / "task_planner.js").read_text(encoding="utf-8")


def _block(start: str, end: str) -> str:
    i = UI.index(start)
    j = UI.index(end, i)
    return UI[i:j]


def test_autosave_only_says_saved_when_the_write_was_accepted():
    body = _block("async function saveTasksNow(", "\n}\n")
    assert "if (!resp.ok) throw" in body
    assert body.index("if (!resp.ok) throw") < body.index("textContent = 'Saved'")


def test_save_button_reports_a_failed_write():
    body = _block("#tp-save-changes').addEventListener", "// Execute")
    assert "if (!resp.ok) throw" in body
    assert "Save failed" in body
    assert body.index("if (!resp.ok) throw") < body.index("'✅ Saved!'")


def test_execute_checks_before_it_claims_a_run_started():
    body = _block("#tp-execute-btn').addEventListener", "chatHistory.scrollTop = chatHistory.scrollHeight;")
    assert "const saved = await fetch('/api/tasks/update'" in body
    assert "if (!saved.ok)" in body, "a failed save still starts the run"
    assert "!resp.ok || !data.job_id" in body, "a refused start still shows Executing"
    # the executing view must only appear after both checks passed
    assert body.index("if (!resp.ok || !data.job_id)") < body.index("<h3>Executing Plan...</h3>")
    assert "Nothing is running." in body


def test_generation_says_what_was_actually_saved():
    body = _block("const notSaved = [];", "// Expose to window")
    assert "if (cm.ok && cd.filepath) filepath = cd.filepath;" in body, "a failed commit still counts as saved"
    assert "notSaved.push(" in body
    assert "if (filepath && notSaved.length)" in body, "a partial result still renders as the whole plan"
    assert body.index("if (filepath && notSaved.length)") < body.index("All projects processed")
