"""Regenerate duplicated the question and kept the answer it was replacing.

The Regenerate button called a handler that copied the last question out of the
page, put it in the box, and sent it again. The question therefore appeared
twice in the chat, the old answer stayed above the new one, and any files
attached to that question were lost.

Now the last question and its answer come off the stored conversation, the chat
is redrawn from what is left, and the question is sent again once with its files.
"""
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = (ROOT / "ui" / "js" / "app.js").read_text(encoding="utf-8")
UTILS = ROOT / "ui" / "js" / "utils.js"


def _trim_source() -> str:
    src = UTILS.read_text(encoding="utf-8")
    start = src.index("export function trimLastExchange(messages) {")
    end = src.index("\n}\n", start) + 3
    return src[start:end].replace("export ", "")


def test_regenerate_replaces_the_last_exchange():
    handler = APP[APP.index("window.__rafiqRegenerate = () => {"):APP.index("const HEADER_ICONS")]
    assert "trimLastExchange(s.messages)" in handler
    assert "s.messages = keep" in handler
    assert "state.files = Array.isArray(ask.files)" in handler, "regenerate drops the files attached to the question"
    assert "loadSession(sessionId, { silent: true })" in handler, "the chat is not redrawn from what is left"
    assert "state.isGenerating" in handler, "regenerate can start a second run on top of a live one"
    assert "input.dispatchEvent(new Event('input'))" not in handler


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed here")
def test_the_trim_keeps_everything_before_the_last_question(tmp_path):
    harness = tmp_path / "trim.js"
    harness.write_text(_HARNESS.replace("__CODE__", json.dumps(_trim_source())))
    out = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=90)
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])

    assert r["one_pair"] == {"keep": [], "ask": {"role": "user", "text": "q1"}}
    assert [m["text"] for m in r["two_pairs"]["keep"]] == ["q1", "a1"]
    assert r["two_pairs"]["ask"]["text"] == "q2"
    assert r["question_only"]["keep"] == []
    assert r["question_only"]["ask"]["text"] == "q1"
    assert r["empty"] == {"keep": [], "ask": None}
    assert r["not_array"] == {"keep": [], "ask": None}
    assert r["two_answers"]["keep"] == [], "the replaced answers were kept"
    assert [m["text"] for m in r["system_first"]["keep"]] == ["s"]


_HARNESS = r"""
const vm = require('vm');
const sandbox = {};
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(__CODE__ + '\nglobalThis.f = trimLastExchange;', sandbox);
const f = sandbox.f;
const u = (t) => ({ role: 'user', text: t });
const a = (t) => ({ role: 'ai', text: t });
console.log(JSON.stringify({
  one_pair: f([u('q1'), a('a1')]),
  two_pairs: f([u('q1'), a('a1'), u('q2'), a('a2')]),
  question_only: f([u('q1')]),
  empty: f([]),
  not_array: f(null),
  two_answers: f([u('q1'), a('a1'), a('a2')]),
  system_first: f([{ role: 'system', text: 's' }, u('q1'), a('a1')])
}));
"""
