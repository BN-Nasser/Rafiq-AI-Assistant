"""The email panel must not call a failed read an empty inbox.

api.js returns the parsed body whatever the HTTP status was, so
/api/email/today answering 400 {"detail": "Email is not connected yet. Run
Google Login from Integrations."} arrived in the panel as an object. The panel
did `data?.emails || data` and renderEmailList saw something with no length, so
it printed "No emails found." - a false statement about the mailbox, and the
same text a genuinely empty inbox shows. A 500 or a network failure landed in
the same place.

emailReadProblem() decides, and the panel now shows the server's own sentence
(or a plain one of ours when the text is a status phrase or a stack trace)
instead of an empty list.
"""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = (ROOT / "ui" / "js" / "app.js").read_text(encoding="utf-8")


def _helper_source() -> str:
    start = APP.index("const EMAIL_TECHNICAL")
    end = APP.index("\n}\n", APP.index("export function emailReadProblem")) + 3
    return APP[start:end].replace("export ", "")


def test_every_email_read_checks_the_problem_before_rendering():
    panel = APP[APP.index("async function initEmailAgentUI"):]
    assert panel.count("const why = emailReadProblem(data);") == 3, "one read path still renders a failure as a list"
    assert "if (why) return showNote(why);" in panel
    assert "const why = emailReadProblem(msg);" in panel, "a failed message read still renders an empty message"


def test_the_panel_never_prints_browser_error_text():
    panel = APP[APP.index("async function initEmailAgentUI"):]
    assert "Failed to load: ${String(" not in panel
    assert "Failed: ${String(" not in panel
    assert "The email list could not be loaded. Try again." in panel
    assert "The message could not be opened. Try again." in panel


def test_server_text_goes_in_as_text_not_html():
    panel = APP[APP.index("async function initEmailAgentUI"):]
    show_note = panel[panel.index("const showNote"):panel.index("const load = async (tab)")]
    assert "textContent = text" in show_note
    assert "innerHTML = text" not in show_note


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed here")
def test_the_decision_itself():
    cases = [
        ({"connected": True, "emails": [], "unread_count": 0}, ""),
        ({"connected": True, "emails": [{"id": "1"}]}, ""),
        ({"drafts": []}, ""),
        ([{"id": "1"}], ""),
        ({}, ""),
        (None, ""),
        ("oops", ""),
        ({"detail": "Email is not connected yet. Run Google Login from Integrations."},
         "Email is not connected yet. Run Google Login from Integrations."),
        ({"error": "Internal Server Error"}, "The email service did not answer. Try again."),
        ({"detail": "Traceback (most recent call last):\n  File \"x.py\", line 3, in f"},
         "The email service did not answer. Try again."),
        ({"detail": "   "}, ""),
    ]
    script = _helper_source() + (
        "\nconst cases = JSON.parse(process.argv[1]);\n"
        "console.log(JSON.stringify(cases.map(([input]) => emailReadProblem(input))));\n"
    )
    out = subprocess.run(
        ["node", "-e", script, json.dumps(cases)],
        capture_output=True, text=True, timeout=60, check=True,
    )
    got = json.loads(out.stdout)
    assert got == [want for _, want in cases]
