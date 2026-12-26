"""The briefing header: interests are the user's words, and an empty list is empty.

renderBriefingDashboard built the summary line by putting each interest into
innerHTML unescaped, so a typed interest was markup the page would run. It also
filled an empty list with a made-up interest ("General AI"), which reads as if he
had picked it. Now each interest is escaped, and an empty list says so.
"""
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
BRIEFING = ROOT / "ui" / "js" / "dashboards" / "briefing.js"
COMPONENTS = ROOT / "ui" / "js" / "components.js"


def _module_source() -> str:
    src = BRIEFING.read_text(encoding="utf-8")
    body = "\n".join(line for line in src.splitlines() if not line.startswith("import "))
    return body.replace("export function", "function")


def _escape_html_source() -> str:
    comp = COMPONENTS.read_text(encoding="utf-8")
    start = comp.index("export function escapeHtml(value) {")
    return comp[start:comp.index("\n}\n", start) + 3].replace("export ", "")


def test_the_summary_escapes_interests_and_never_invents_one():
    src = BRIEFING.read_text(encoding="utf-8")
    assert "escapeHtml" in src.split("renderBriefingDashboard")[0], "escapeHtml is not imported"
    summary = src[src.index("const interestPills"):src.index("headerTextGroup.appendChild")]
    assert "escapeHtml(String(i))" in summary
    assert "General AI" not in src, "an empty interest list is filled with a made-up interest"
    assert "None set yet" in summary


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed here")
def test_the_rendered_header(tmp_path):
    harness = tmp_path / "brief.js"
    harness.write_text(_HARNESS
                       .replace("__ESC__", json.dumps(_escape_html_source()))
                       .replace("__BODY__", json.dumps(_module_source())))
    out = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=90)
    assert out.returncode == 0, out.stderr
    result = json.loads(out.stdout.strip().splitlines()[-1])

    typed = result["injected"]
    assert '<span class="interest-pill-sm">AI</span>' in typed
    assert "&lt;img src=x onerror=alert(1)&gt;" in typed, "a typed interest reached the page as markup"
    assert "<img src=x" not in typed
    assert "4 articles processed" in typed

    empty = result["empty"]
    assert "None set yet" in empty
    assert "General AI" not in empty
    assert "0 articles processed" in empty


_HARNESS = r"""
const vm = require('vm');
const captured = {};
const el = (tag) => ({
  tag, className: '', innerHTML: '', style: {}, _children: [],
  querySelector: () => null, remove() {}, appendChild(c) { captured.summary = c.innerHTML; },
  classList: { add() {}, remove() {} }, click() {}
});
const document = {
  querySelector(sel) {
    if (sel === '.header-text-group') return el('div');
    if (sel === '.dashboard-body') return el('div');
    return el('div');
  },
  getElementById() { return el('div'); },
  createElement(t) { return el(t); },
  querySelectorAll() { return []; }
};
const sandbox = {
  document, console, Date, String,
  renderNewsArticles() {}, renderDownloads() {}, renderBriefingEmails() {}, renderTasksSuite() {},
  parseMarkdownLegacy: (s) => s
};
sandbox.parseMarkdown = (s) => s;
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(__ESC__ + '\n' + __BODY__ + '\nglobalThis.render = renderBriefingDashboard;', sandbox);
const show = () => {};
sandbox.render({ interests: ['AI', '<img src=x onerror=alert(1)>'], articles_count: 4 }, 'job1', show);
const injected = captured.summary;
captured.summary = '';
sandbox.render({ interests: [], articles_count: 0 }, 'job1', show);
console.log(JSON.stringify({ injected, empty: captured.summary }));
"""
