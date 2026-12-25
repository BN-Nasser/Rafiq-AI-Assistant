"""Two more places where text became markup.

- renderSidebarHistory wrote each saved chat's title into the sidebar as HTML,
  and its id into an attribute. A title is whatever the user typed or pasted.
- renderFilePreview wrote the attached file's name into the card as HTML. A file
  name comes from disk, so a file named with markup ran it in the page.
- The presentation editor wrote a slide title into a value attribute (escaping
  only quotes) and the slide body into a textarea, where a literal </textarea>
  ends the element early.

The page shares an origin with the local API, so markup that runs here can read
mail, files and messages. All four go through escapeHtml() from components.js.
"""
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = (ROOT / "ui" / "js" / "app.js").read_text(encoding="utf-8")
COMPONENTS = (ROOT / "ui" / "js" / "components.js").read_text(encoding="utf-8")


def _block(start_marker: str) -> str:
    start = APP.index(start_marker)
    end = APP.index("\nfunction ", start + len(start_marker))
    return APP[start:end]


def test_the_sidebar_escapes_titles_and_ids():
    body = _block("function renderSidebarHistory()")
    assert "${escapeHtml(s.title) || 'Chat'}" in body
    assert 'data-id="${escapeHtml(id)}"' in body
    assert "${s.title || 'Chat'}" not in body


def test_the_file_card_escapes_the_name():
    body = _block("function renderFilePreview()")
    assert "${escapeHtml(f.name)}" in body
    assert "${f.name}" not in body


def test_the_slide_editor_escapes_its_fields():
    assert 'value="${escapeHtml(slide.title)}"' in APP
    assert "${escapeHtml((slide.content || []).join('\\n'))}" in APP
    assert "slide.title.replace(/\"/g, '&quot;')" not in APP


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed here")
def test_hostile_titles_and_names_stay_text(tmp_path):
    esc = COMPONENTS[COMPONENTS.index("export function escapeHtml"):COMPONENTS.index("/** A link target")]
    code = (esc
            + _block("function renderSidebarHistory()")
            + _block("function renderFilePreview()")).replace("export ", "")
    harness = tmp_path / "render.js"
    harness.write_text(_HARNESS.replace("__CODE__", json.dumps(code)))
    out = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=90, check=True)
    result = json.loads(out.stdout.strip().splitlines()[-1])

    assert result["side_script"] is False
    assert result["side_img"] is False
    assert result["side_escaped"] is True
    assert result["files_bold"] is False
    assert result["files_escaped"] is True
    assert result["image_kept"] is True


_HARNESS = r"""
const vm = require('vm');
const code = __CODE__;
function makeEl(id) { return { id, innerHTML: '', style: {}, querySelectorAll(){ return []; }, addEventListener(){}, getAttribute(){ return null; } }; }
const els = {};
const sandbox = { console, String, Array, Object, JSON,
  document: { getElementById: (id) => els[id] || (els[id] = makeEl(id)) },
  byId: (id) => els[id] || (els[id] = makeEl(id)),
  sessionId: 's1',
  sessions: { s1: { title: '<img src=x onerror=alert(1)>', timestamp: 2 },
              '"><script>alert(2)</script>': { title: 'ok', timestamp: 1 } },
  state: { files: [{ name: '<b>invoice</b>.pdf', type: 'application/pdf' },
                   { name: 'photo.png', type: 'image/png' }] },
  URL: { createObjectURL: () => 'blob:x' },
  saveSessions(){}, loadSession(){}, renderSidebarHistory(){} };
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(code + '\nglobalThis.__x = { renderSidebarHistory, renderFilePreview };', sandbox);
sandbox.__x.renderSidebarHistory();
sandbox.__x.renderFilePreview();
const side = els['history-list'] ? els['history-list'].innerHTML : '';
const filesHtml = els['input-files-preview'] ? els['input-files-preview'].innerHTML : '';
console.log(JSON.stringify({
  side_script: /<script/i.test(side), side_img: /<img/i.test(side),
  side_escaped: side.includes('&lt;img src=x onerror=alert(1)&gt;'),
  files_bold: /<b>invoice<\/b>/.test(filesHtml),
  files_escaped: filesHtml.includes('&lt;b&gt;invoice&lt;/b&gt;.pdf'),
  image_kept: filesHtml.includes('blob:x')
}));
"""
