"""The interests panel must not claim a read or a save that did not happen.

Two shapes of the same bug in ui/js/interests.js:

- load() took the parsed body from api.js (which never throws on a bad status)
  and read data.interests || [], so an unreadable sources file - the route now
  answers 500 instead of the defaults - rendered as "No interests selected.
  Defaulting to AI." and a hidden badge, which is a claim about what the user
  saved.
- save() awaited api.saveInterests() and then wrote "Saved! ✓" and closed. The
  route answers 500 {"status": "error", "error": "Interests were not saved: ..."}
  when the file cannot be written, so a failed save looked exactly like a good
  one.

The route also had to learn to say so: SourceManagerTool falls back to default
settings when the sources file cannot be parsed, and get_interests_config()
returned that default as if it were the user's own list.
"""
import json
import pathlib
import shutil
import subprocess
import sys
import types

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = (ROOT / "ui" / "js" / "interests.js").read_text(encoding="utf-8")


def _route_with(load_error: str, config: dict):
    class FakeTool:
        def __init__(self):
            self.load_error = load_error

        def get_interests_config(self):
            return config

    saved = sys.modules.get("agents.scout_agent.tools.source_manager_tool")
    sys.modules["agents.scout_agent.tools.source_manager_tool"] = types.SimpleNamespace(SourceManagerTool=FakeTool)
    try:
        import config.routes.interests as route
        return route.get_interests()
    finally:
        if saved is None:
            sys.modules.pop("agents.scout_agent.tools.source_manager_tool", None)
        else:
            sys.modules["agents.scout_agent.tools.source_manager_tool"] = saved


def test_an_unreadable_sources_file_is_not_an_empty_interest_list():
    out = _route_with("unreadable", {"interests": [], "max_topics": 20})
    assert getattr(out, "status_code", None) == 500
    assert b"could not be read" in out.body


def test_a_readable_file_returns_the_config():
    out = _route_with("", {"interests": ["AI"], "max_topics": 15})
    assert out == {"interests": ["AI"], "max_topics": 15}


def test_the_panel_checks_the_read():
    assert "!Array.isArray(data.interests)" in UI, "a failed read is still read as an empty selection"
    assert "this.loadFailed = true;" in UI
    assert "Your interests could not be checked just now." in UI
    assert "if (this.loadFailed) { this.badge.classList.add('hidden'); return; }" in UI


def test_the_panel_checks_the_save():
    assert "const saved = !!res && res.status === 'success' && !res.error;" in UI
    save = UI[UI.index("async save()"):UI.index("    updateBadge() {")]
    assert save.index("if (!saved)") < save.index("'Saved! ✓'"), "Saved! is still written before the check"
    assert "return;" in save, "a refused save still closes the panel"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed here")
def test_the_panel_behaviour(tmp_path):
    harness = tmp_path / "interests.js"
    harness.write_text(_HARNESS)
    import os

    env = dict(os.environ, RAFIQ_ROOT=str(ROOT))
    out = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=90, check=True, env=env)
    result = json.loads(out.stdout.strip().splitlines()[-1])

    assert result["load_failed"]["tags"] == "Your interests could not be checked just now."
    assert result["load_failed"]["badge_hidden"] is True
    assert result["load_empty"]["tags"] == "No interests selected. Defaulting to AI."
    assert result["save_refused"]["button"] == "Save Interests"
    assert result["save_refused"]["toast"] == "Interests were not saved: disk full"
    assert result["save_refused"]["closed"] is False
    assert result["save_ok"]["button"] == "Save Interests"
    assert result["save_ok"]["toasts"] == 0


_HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const path = require('path');
const root = process.env.RAFIQ_ROOT;
let src = fs.readFileSync(path.join(root, 'ui/js/interests.js'), 'utf8');
src = src.replace(/^import .*$/gm, '').replace(/^export /gm, '');
src += '\nglobalThis.__C = InterestsManager;\n';

function makeEl(id) {
  const el = { id, innerHTML: '', textContent: '', value: '',
    classList: { _s: new Set(), add(c){this._s.add(c);}, remove(c){this._s.delete(c);}, contains(c){return this._s.has(c);}, toggle(){} },
    addEventListener(){}, contains(){ return false; }, querySelectorAll(){ return []; }, appendChild(){}, style: {}, dataset: {} };
  return el;
}

function build(getRes, saveRes) {
  const els = {};
  for (const id of ['interests-modal','interests-btn','close-interests','save-interests','interest-search','search-suggestions','selected-interests','trending-topics','interests-count','topics-count-slider','topics-count-value']) els[id] = makeEl(id);
  const toasts = [];
  const sandbox = { console, document: { getElementById: (id) => els[id] || null, addEventListener(){}, querySelectorAll(){ return []; }, createElement: () => makeEl('c') },
    api: { getInterests: async () => getRes, saveInterests: async () => saveRes },
    showToast: (m, k) => toasts.push([m, k]), setTimeout: (fn) => { fn(); return 0; }, clearTimeout(){}, parseInt, JSON };
  sandbox.globalThis = sandbox; sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(src, sandbox);
  return { sandbox, els, toasts };
}

(async () => {
  const result = {};

  let t = build({ status: 'error', error: 'Your interests could not be read just now.' }, null);
  new t.sandbox.__C();
  await new Promise(r => setTimeout(r, 5));
  result.load_failed = { tags: t.els['selected-interests'].innerHTML.replace(/<[^>]+>/g, ''), badge_hidden: t.els['interests-count'].classList.contains('hidden') };

  t = build({ interests: [], max_topics: 20 }, null);
  new t.sandbox.__C();
  await new Promise(r => setTimeout(r, 5));
  result.load_empty = { tags: t.els['selected-interests'].innerHTML.replace(/<[^>]+>/g, '') };

  t = build({ interests: ['AI'], max_topics: 20 }, { status: 'error', error: 'Interests were not saved: disk full' });
  let m = new t.sandbox.__C();
  await new Promise(r => setTimeout(r, 5));
  await m.save();
  result.save_refused = { button: t.els['save-interests'].textContent, toast: (t.toasts[0] || [''])[0], closed: t.els['interests-modal'].classList.contains('hidden') };

  t = build({ interests: ['AI'], max_topics: 20 }, { status: 'success' });
  m = new t.sandbox.__C();
  await new Promise(r => setTimeout(r, 5));
  await m.save();
  result.save_ok = { button: t.els['save-interests'].textContent, toasts: t.toasts.length };

  console.log(JSON.stringify(result));
})();
"""
