"""The code block's Copy button did nothing, and a failed copy was silent.

renderCodeBlock wired its Copy button to copyToClipboard(code, copyBtn), a
function that exists nowhere in the repository: every click threw a
ReferenceError, so the button was dead. The message-level Copy button did call
the clipboard but swallowed the failure, so a copy that did not happen looked
exactly like one that did.

Now copyToClipboard exists, falls back to a hidden textarea when the async
clipboard is unavailable (plain http, older engines), leaves no stray field
behind, and returns whether the copy happened so both buttons can say so.
"""
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
COMPONENTS = ROOT / "ui" / "js" / "components.js"


def _copy_source() -> str:
    src = COMPONENTS.read_text(encoding="utf-8")
    start = src.index("export async function copyToClipboard(text) {")
    end = src.index("\n}\n", start) + 3
    return src[start:end].replace("export ", "")


def test_the_copy_helper_exists_and_both_buttons_say_when_it_failed():
    src = COMPONENTS.read_text(encoding="utf-8")
    assert "export async function copyToClipboard(text) {" in src

    block = src[src.index("copyBtn.onclick = async () => {"):src.index("// Header layout:")]
    assert "await copyToClipboard(code)" in block
    assert "Copy failed" in block, "a code-block copy that failed says nothing"

    message = src[src.index("copyBtn.addEventListener('click', async (e) => {"):src.index("regenBtn.addEventListener")]
    assert "await copyToClipboard(contentContainer.innerText.trim())" in message
    assert "Could not copy" in message, "a message copy that failed looks like a copy that worked"


def test_the_dead_run_button_is_gone():
    """Run dispatched a 'run-code' event that nothing in the repo listens for."""
    src = COMPONENTS.read_text(encoding="utf-8")
    assert "run-code" not in src, "a Run button is back but nothing listens for it"
    assert "code-run-btn" not in src


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed here")
def test_the_copy_helper_behavior(tmp_path):
    harness = tmp_path / "copy.js"
    harness.write_text(_HARNESS.replace("__CODE__", json.dumps(_copy_source())))
    out = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=90)
    assert out.returncode == 0, out.stderr
    result = json.loads(out.stdout.strip().splitlines()[-1])

    ok = result["clipboard_ok"]
    assert ok["ok"] is True and ok["log"]["written"] == "hello"
    assert ok["log"]["exec"] == 0, "the fallback ran even though the clipboard worked"

    fallback = result["clipboard_reject_fallback"]
    assert fallback["ok"] is True
    assert fallback["log"]["exec"] == 1
    assert fallback["log"]["removed"] == fallback["log"]["appended"] == 1

    plain_http = result["no_clipboard_exec_true"]
    assert plain_http["ok"] is True and plain_http["log"]["selected"] is True

    assert result["exec_false"]["ok"] is False
    assert result["exec_throws"]["ok"] is False
    assert result["exec_throws"]["log"]["removed"] == 1, "a thrown copy left the hidden field in the page"

    assert result["null_text"]["ok"] is True
    assert result["null_text"]["log"]["written"] == ""


_HARNESS = r"""
const vm = require('vm');
const code = __CODE__;
async function run(env) {
  const log = { appended: 0, removed: 0, selected: false, exec: 0, written: null };
  const sandbox = {
    navigator: env.clipboard === 'ok' ? { clipboard: { writeText: async (t) => { log.written = t; } } }
             : env.clipboard === 'reject' ? { clipboard: { writeText: async () => { throw new Error('denied'); } } }
             : {},
    document: {
      createElement: () => ({ value: '', parentNode: null, setAttribute() {}, style: {}, select() { log.selected = true; } }),
      body: {
        appendChild(el) { log.appended++; el.parentNode = {}; },
        removeChild(el) { log.removed++; el.parentNode = null; }
      },
      execCommand: () => { log.exec++; if (env.exec === 'throw') throw new Error('nope'); return env.exec === true; }
    }
  };
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(code + '\nglobalThis.f = copyToClipboard;', sandbox);
  const ok = await sandbox.f(env.text === undefined ? 'hello' : env.text);
  return { ok, log };
}
(async () => {
  console.log(JSON.stringify({
    clipboard_ok: await run({ clipboard: 'ok', exec: false }),
    clipboard_reject_fallback: await run({ clipboard: 'reject', exec: true }),
    no_clipboard_exec_true: await run({ clipboard: 'none', exec: true }),
    exec_false: await run({ clipboard: 'none', exec: false }),
    exec_throws: await run({ clipboard: 'none', exec: 'throw' }),
    null_text: await run({ clipboard: 'ok', text: null })
  }));
})();
"""
