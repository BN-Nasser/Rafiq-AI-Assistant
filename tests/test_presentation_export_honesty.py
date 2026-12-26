"""An export button that does nothing is worse than one that says it failed.

The presentation builder's Export HTML / PPTX / PDF buttons posted to
/api/presentation/render and only looked for data.download_url. The route answers
500 with {"error": "The presentation could not be rendered."} when it cannot
render, and a 200 without a download_url is possible too. In both cases the
button re-enabled itself and nothing else happened: no file, no message.

Now presentationExportProblem() decides, and a failure says so with the server's
own sentence, or with one of ours when the text is a status phrase or a stack
trace. The network path shows the same sentence and logs the browser error.
"""
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = (ROOT / "ui" / "js" / "app.js").read_text(encoding="utf-8")


def _problem_source() -> str:
    start = APP.index("export function presentationExportProblem")
    end = APP.index("\nfunction buildRevealHTML")
    return APP[start:end]


def test_the_export_checks_the_answer():
    body = APP[APP.index("if (e.target.closest('.export-btn')) {"):APP.index("function buildRevealHTML")]
    assert "const problem = presentationExportProblem(res.ok, data);" in body
    assert "if (problem) {" in body
    assert "sayExportFailed(problem);" in body
    # the download only happens after the check
    assert body.index("const problem = presentationExportProblem") < body.index("a.download = '';")
    assert "showToast(sentence, 'error')" in body


def test_a_network_failure_says_something():
    body = APP[APP.index("if (e.target.closest('.export-btn')) {"):APP.index("function buildRevealHTML")]
    catch = body[body.index(".catch((err) => {"):]
    assert "sayExportFailed(presentationExportProblem(false, null));" in catch
    assert "err.message" not in catch, "the browser's network text reaches the toast"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed here")
def test_the_decision(tmp_path):
    harness = tmp_path / "export.js"
    harness.write_text(_HARNESS.replace("__CODE__", json.dumps(_problem_source().replace("export ", ""))))
    out = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=90, check=True)
    result = json.loads(out.stdout.strip().splitlines()[-1])
    generic = "The file could not be made. Try again."

    assert result["ok"] == ""
    assert result["server_sentence"] == "The presentation could not be rendered."
    assert result["ok_without_url"] == generic
    assert result["status_phrase"] == generic
    assert result["traceback"] == generic
    assert result["nothing"] == generic


_HARNESS = r"""
const vm = require('vm');
const code = __CODE__;
const sandbox = { String };
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(code + '\nglobalThis.f = presentationExportProblem;', sandbox);
const f = sandbox.f;
console.log(JSON.stringify({
  ok: f(true, { download_url: '/api/presentation/download/x.pptx' }),
  server_sentence: f(false, { error: 'The presentation could not be rendered.' }),
  ok_without_url: f(true, {}),
  status_phrase: f(false, { detail: 'Internal Server Error' }),
  traceback: f(false, { detail: 'Traceback (most recent call last):\n  File "x.py", line 2' }),
  nothing: f(false, null)
}));
"""
