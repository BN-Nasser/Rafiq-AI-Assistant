"""The model picker must not name a model the server refused to load.

ui/js/app.js drew the chosen model in the chip, saved it to localStorage and
then called /api/models/load in the background with the error swallowed. The
route answers 400 {"error": ...} when the profile cannot be loaded, so a
refused switch still showed the new model's name above answers coming from the
old one. The startup path had the same shape: a saved preference was drawn as
current before the server had been asked.

The chip now keeps the new name only when the server says the switch happened;
otherwise it goes back to the previous name, leaves the saved preference alone
and says so. At startup a refused saved preference is replaced by the model the
server reports it is running.
"""
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = (ROOT / "ui" / "js" / "app.js").read_text(encoding="utf-8")


def _picker_source() -> str:
    start = APP.index("const MODEL_META = {")
    end = APP.index("// --- Email Agent (minimal")
    return APP[start:end]


def test_the_switch_is_awaited_before_the_name_changes():
    body = APP[APP.index("btn.addEventListener('click', async () => {"):APP.index("  } catch (e) {\n    label.textContent = 'Models unavailable';")]
    assert "res = await api.loadModel(m);" in body, "the switch is still fire-and-forget"
    assert "const switched = !!res && (res.status === 'success' || res.ok === true);" in body
    # the saved preference is written only after the server agreed
    assert body.index("if (switched) {") < body.index("localStorage.setItem('rafiq_preferred_model', m);")
    assert "label.textContent = before.label;" in body
    assert "could not switch to" in body


def test_a_saved_preference_is_checked_before_it_is_shown():
    body = APP[APP.index("const savedModel = localStorage.getItem('rafiq_preferred_model');"):APP.index("const res = await api.getModels();")]
    assert "const res = await api.loadModel(savedModel);" in body, "startup still fires the load and forgets it"
    assert "if (!switched)" in body
    assert "readActiveModel()" in body, "a refused preference is not replaced by what is really running"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed here")
def test_the_picker_keeps_the_old_name_when_the_server_refuses(tmp_path):
    harness = tmp_path / "picker.js"
    harness.write_text(_HARNESS.replace("__PICKER_SOURCE__", json.dumps(_picker_source())))
    out = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=90, check=True)
    result = json.loads(out.stdout)

    assert result["accept"]["label"] != "Gemini 3.1 Flash Lite"
    assert result["accept"]["saved"] == "qwen3:8b"
    assert result["accept"]["toasts"] == 0

    assert result["refuse"]["label"] == "Gemini 3.1 Flash Lite"
    assert result["refuse"]["saved"] is None
    assert "could not switch" in result["refuse"]["toast"]

    assert result["startup_refused"]["label"] == "Gemini 3.1 Flash Lite"
    assert result["startup_accepted"]["label"] != "Gemini 3.1 Flash Lite"


_HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const code = __PICKER_SOURCE__;

function makeEl(id) {
  return { id, innerHTML: '', textContent: '', classList: { add(){}, remove(){}, toggle(){} },
    addEventListener(ev, fn) { (this.h ||= {})[ev] = fn; },
    querySelectorAll() { return this._btns || []; } };
}

function build(loadResults, saved) {
  const els = { 'model-select-trigger': makeEl('t'), 'model-select-options': makeEl('o'),
                'current-model-label': makeEl('l'), 'current-model-icon': makeEl('i') };
  let call = 0;
  const toasts = [];
  const sandbox = { console,
    localStorage: { _d: {}, getItem(k){ return this._d[k] ?? null; }, setItem(k,v){ this._d[k]=String(v); }, removeItem(k){ delete this._d[k]; } },
    document: { addEventListener(){}, getElementById: (id) => els[id] || null },
    byId: (id) => els[id] || null,
    showToast: (m, k) => toasts.push([m, k]),
    api: {
      getModels: async () => ({ models: ['gemini-2.0-flash', 'qwen3:8b'] }),
      loadModel: async () => { const r = loadResults[Math.min(call, loadResults.length - 1)]; call++; return r; },
    },
    fetch: async () => ({ json: async () => ({ api_model: 'gemini-2.0-flash', api_provider: 'api' }) }),
  };
  sandbox.globalThis = sandbox; sandbox.window = sandbox;
  if (saved) sandbox.localStorage.setItem('rafiq_preferred_model', saved);
  vm.createContext(sandbox);
  vm.runInContext(code + '\nglobalThis.__f = initTopModelDropdown;', sandbox);
  const btns = ['gemini-2.0-flash', 'qwen3:8b'].map((m) => ({
    getAttribute: () => m, addEventListener(ev, fn) { this.fn = fn; },
  }));
  els['model-select-options']._btns = btns;
  return { sandbox, els, btns, toasts };
}

(async () => {
  const result = {};

  let t = build([{ status: 'success', model: 'qwen3:8b' }]);
  await t.sandbox.__f();
  await t.btns[1].fn();
  result.accept = { label: t.els['current-model-label'].textContent,
                    saved: t.sandbox.localStorage.getItem('rafiq_preferred_model'), toasts: t.toasts.length };

  t = build([{ error: 'profile not found' }]);
  await t.sandbox.__f();
  await t.btns[1].fn();
  result.refuse = { label: t.els['current-model-label'].textContent,
                    saved: t.sandbox.localStorage.getItem('rafiq_preferred_model'),
                    toast: (t.toasts[0] || [''])[0] };

  t = build([{ error: 'nope' }], 'qwen3:8b');
  await t.sandbox.__f();
  result.startup_refused = { label: t.els['current-model-label'].textContent };

  t = build([{ status: 'success' }], 'qwen3:8b');
  await t.sandbox.__f();
  result.startup_accepted = { label: t.els['current-model-label'].textContent };

  console.log(JSON.stringify(result));
})();
"""
