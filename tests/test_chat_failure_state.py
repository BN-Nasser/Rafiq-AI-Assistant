"""A chat that failed must not look like one that is still thinking.

sendMessage() collapsed the thought-process pill with a green tick when the run
finished, and on a throw it removed the typing indicator and wrote
"Error: <browser text>" into the bubble while leaving the pill spinning with an
active step and no verdict. A response with no job and no reply was drawn as
"No response received." and then given the same green tick, because nothing
checked that a run had started.

Now markPipelineFinished() closes the pill either way - green and timed on
success, red and "(stopped)" on failure - a response with no run throws, and the
bubble gets a sentence of ours instead of the browser's error text.
"""
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = (ROOT / "ui" / "js" / "app.js").read_text(encoding="utf-8")


def _finisher_source() -> str:
    start = APP.index("function markPipelineFinished")
    end = APP.index("\nfunction ", start + 10)
    return APP[start:end]


def _send_body() -> str:
    start = APP.index("async function sendMessage()")
    end = APP.index("function bindInputButton", start)
    return APP[start:end]


def test_a_response_without_a_run_is_a_failure():
    body = _send_body()
    assert "throw new Error('no_run_started');" in body
    assert body.index("throw new Error('no_run_started');") < body.index("addChatMessage(messages, 'ai'")


def test_the_failure_path_closes_the_pill():
    body = _send_body()
    assert "markPipelineFinished(tracker, false," in body
    assert "markPipelineFinished(tracker, true," in body
    assert "statusIcon.innerHTML = `<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"#10b981\"" not in body, \
        "the success tick is still inlined somewhere else"


def test_the_failure_text_is_a_sentence():
    body = _send_body()
    assert "`Error: ${e.message" not in body
    assert "Rafiq could not answer that. Check the connection and try again." in body
    assert "Rafiq did not start a run. Try again." in body


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed here")
def test_the_pill_shows_how_the_run_ended(tmp_path):
    harness = tmp_path / "pill.js"
    harness.write_text(_HARNESS.replace("__CODE__", json.dumps(_finisher_source())))
    out = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=90, check=True)
    result = json.loads(out.stdout.strip().splitlines()[-1])

    assert result["ok_text"] == "Rafiq thought process (12.3s)"
    assert result["ok_green"] is True
    assert result["ok_collapsed"] is True
    assert result["fail_text"] == "Rafiq thought process (stopped)"
    assert result["fail_red"] is True


_HARNESS = r"""
const vm = require('vm');
const code = __CODE__;
function makeEl() { return { innerHTML: '', textContent: '', style: {},
  classList: { _s: new Set(), add(c){this._s.add(c);}, remove(c){this._s.delete(c);}, contains(c){return this._s.has(c);} } }; }
function build() {
  const parts = { '.pipeline-dropdown': makeEl(), '.header-toggle-btn svg': makeEl(),
                  '.pill-status-icon': makeEl(), '.pill-status-text': makeEl() };
  const wrapper = { classList: { _s: new Set(['expanded']), remove(c){this._s.delete(c);}, contains(c){return this._s.has(c);} },
                    querySelector: (s) => parts[s] || null };
  return { tracker: { wrapper }, parts };
}
const sandbox = { console, Number, String };
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(code + '\nglobalThis.f = markPipelineFinished;', sandbox);
const a = build();
sandbox.f(a.tracker, true, 12.34);
const b = build();
sandbox.f(b.tracker, false, 3);
sandbox.f(null, false, 1);
console.log(JSON.stringify({
  ok_text: a.parts['.pill-status-text'].textContent,
  ok_green: a.parts['.pill-status-icon'].innerHTML.includes('#10b981'),
  ok_collapsed: !a.tracker.wrapper.classList.contains('expanded'),
  fail_text: b.parts['.pill-status-text'].textContent,
  fail_red: b.parts['.pill-status-icon'].innerHTML.includes('#ef4444')
}));
"""
