"""Two more screens that reported a state nobody had checked.

1. The context-usage meter (ui/js/app.js refreshContextUsage) read
   api.getMemoryStats() and defaulted every field to 0, so a failed read drew
   "0%" used and "100%" free. api.js hands back the error body instead of
   throwing, so the catch never ran either.
2. The integration connect form (ui/js/control-center.js) posted credentials
   and then announced "<platform> connected successfully!" without looking at
   the answer. POST /api/integrations/save-config returns 200 with
   {"status": "error", "message": "The configuration was not saved."} when the
   credentials file cannot be written, so a failed save was reported as a
   successful connection.

The meter now shows a dash for every figure it did not read, and the form reads
the answer: a failed save keeps the form open with the server's sentence, and a
good one repeats the server's own message.
"""
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = (ROOT / "ui" / "js" / "app.js").read_text(encoding="utf-8")
CC = (ROOT / "ui" / "js" / "control-center.js").read_text(encoding="utf-8")


def _meter_source() -> str:
    start = APP.index("function formatPct(v)")
    end = APP.index("function loadSessions()")
    return APP[start:end]


def _outcome_source() -> str:
    start = CC.index("function integrationSaveOutcome")
    end = CC.index("class ControlCenter {")
    return CC[start:end]


def test_the_meter_does_not_invent_zeroes():
    body = _meter_source()
    assert "const usage = st?.context_usage || st?.usage || null;" in body
    assert "if (!usage && st?.total_context_pct == null) { unknown(); return; }" in body
    assert "setText(id, '—')" in body, "a failed read still writes a number"
    # the old behaviour
    assert "setText('context-usage-badge', '0%');" not in body


def test_the_connect_form_reads_the_answer():
    handler = CC[CC.index("const saveHandler = async () => {"):CC.index("saveBtn.onclick = saveHandler;")]
    assert "const outcome = integrationSaveOutcome(res);" in handler
    assert "if (!outcome.ok)" in handler
    assert handler.index("if (!outcome.ok)") < handler.index("showToast(outcome.message, 'success')")
    assert "return;" in handler, "a failed save still closes the form"
    assert "connected successfully" not in handler, "the form still claims a connection it did not verify"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed here")
def test_the_meter_behaviour(tmp_path):
    harness = tmp_path / "meter.js"
    harness.write_text(_METER_HARNESS.replace("__SRC__", json.dumps(_meter_source())))
    out = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=90, check=True)
    result = json.loads(out.stdout)

    assert result["read"]["context-usage-badge"] == "42%"
    assert result["read"]["ctx-free"] == "58%"
    assert set(result["failed"].values()) == {"—"}
    assert set(result["empty"].values()) == {"—"}
    assert result["zero"]["context-usage-badge"] == "0%"
    assert result["zero"]["ctx-free"] == "100%"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed here")
def test_the_connect_outcome_behaviour(tmp_path):
    harness = tmp_path / "outcome.js"
    harness.write_text(_OUTCOME_HARNESS.replace("__SRC__", json.dumps(_outcome_source())))
    out = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=90, check=True)
    result = json.loads(out.stdout)

    assert result["ok"] == {"ok": True, "message": "Configuration for notion updated."}
    assert result["failed"] == {"ok": False, "message": "The configuration was not saved."}
    assert result["junk"]["ok"] is False


_METER_HARNESS = r"""
const vm = require('vm');
const code = __SRC__;
function build(stats) {
  const texts = {};
  const sandbox = { console, Number, Math,
    setText: (id, v) => { texts[id] = v; },
    api: { getMemoryStats: async () => stats } };
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(code + '\nglobalThis.__f = refreshContextUsage;', sandbox);
  return { sandbox, texts };
}
(async () => {
  const result = {};
  let t = build({ context_usage: { total_pct: 42, system_prompt_pct: 10, facts_memory_pct: 5, events_memory_pct: 7, preferences_pct: 3, conversation_buffer_pct: 17 } });
  await t.sandbox.__f(); result.read = t.texts;
  t = build({ detail: 'Internal Server Error' });
  await t.sandbox.__f(); result.failed = t.texts;
  t = build({});
  await t.sandbox.__f(); result.empty = t.texts;
  t = build({ usage: { total_pct: 0, buffer: 0 } });
  await t.sandbox.__f(); result.zero = t.texts;
  console.log(JSON.stringify(result));
})();
"""

_OUTCOME_HARNESS = r"""
const vm = require('vm');
const code = __SRC__;
const sandbox = { console };
vm.createContext(sandbox);
vm.runInContext(code + '\nglobalThis.f = integrationSaveOutcome;', sandbox);
const f = sandbox.f;
console.log(JSON.stringify({
  ok: f({ status: 'success', message: 'Configuration for notion updated.' }),
  failed: f({ status: 'error', message: 'The configuration was not saved.' }),
  junk: f({ detail: 'Internal Server Error' }),
}));
"""
