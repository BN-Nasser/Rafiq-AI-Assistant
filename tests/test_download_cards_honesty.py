"""A download card must not offer a file the server no longer has.

renderDownloads built a "Download DOCX/PDF" link from the path recorded in the
run's state. That path only says a file was written once: a server restart clears
the job table, and a cleanup can remove the file, so the card kept offering a
download that answered 404 with a page of JSON.

The card now asks the server (HEAD) once when it is drawn and, when the answer is
no, turns into "File is no longer on the server" with the reason in its title.
"""
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
COMPONENTS = (ROOT / "ui" / "js" / "components.js").read_text(encoding="utf-8")


def _downloads_source() -> str:
    start = COMPONENTS.index("export function renderDownloads")
    end = COMPONENTS.index("export function renderBriefingEmails")
    return COMPONENTS[start:end]


def test_the_card_checks_the_file():
    body = _downloads_source()
    assert "fetch(href, { method: 'HEAD' })" in body
    assert "if (!r.ok) markMissing();" in body
    assert ".catch(markMissing)" in body, "a failed check leaves the link in place"
    assert "link.removeAttribute('href');" in body, "a missing file still offers a link"
    assert "File is no longer on the server" in body


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed here")
def test_the_card_behaviour(tmp_path):
    harness = tmp_path / "downloads.js"
    harness.write_text(_HARNESS.replace("__CODE__", json.dumps(_downloads_source().replace("export ", ""))))
    out = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=90, check=True)
    result = json.loads(out.stdout.strip().splitlines()[-1])

    assert result["missing"]["text"] == "File is no longer on the server"
    assert result["missing"]["href"] is None
    assert "no longer has this file" in result["missing"]["title"]
    assert result["present"]["text"] == "Download"
    assert result["present"]["href"] == "/api/download/j1/word"


_HARNESS = r"""
const vm = require('vm');
const code = __CODE__;
function makeEl(tag) {
  return { tag, innerHTML: '', textContent: '', style: {}, children: [], attrs: {}, title: '', className: '',
    setAttribute(k, v) { this.attrs[k] = v; }, getAttribute(k) { return this.attrs[k] || null; },
    removeAttribute(k) { delete this.attrs[k]; }, appendChild(c) { this.children.push(c); },
    querySelectorAll() { return this._links || []; } };
}
function build(links, ok) {
  const grid = makeEl('div');
  grid._links = links;
  const sandbox = { console, Promise, fetch: async () => ({ ok }), createElement: () => grid };
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(code + '\nglobalThis.__f = renderDownloads;', sandbox);
  sandbox.__f(makeEl('div'), '/api/download/j1/word', '/api/download/j1/pdf');
  return links;
}
function link(href) { const a = makeEl('a'); a.setAttribute('href', href); a.textContent = 'Download'; return a; }
(async () => {
  let l1 = link('/api/download/j1/word');
  build([l1], false);
  await new Promise(r => setTimeout(r, 10));
  const missing = { text: l1.textContent, href: l1.getAttribute('href'), title: l1.title };

  l1 = link('/api/download/j1/word');
  build([l1], true);
  await new Promise(r => setTimeout(r, 10));
  const present = { text: l1.textContent, href: l1.getAttribute('href') };

  console.log(JSON.stringify({ missing, present }));
})();
"""
