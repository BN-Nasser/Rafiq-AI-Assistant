"""An attachment that never reached the server looked attached.

task_planner.js draws the attachment chip as soon as a file is picked and then
uploads it in the background. On a failed upload it returned null and nothing
else happened: the chip kept showing the file as attached while the server had
nothing, so a plan could be committed with an attachment that pointed at no file.

Now a failed upload marks the attachment and says so once: the chip reads
"name (not uploaded)" and a toast names the file.
"""
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLANNER = (ROOT / "ui" / "js" / "task_planner.js").read_text(encoding="utf-8")


def _label_source() -> str:
    start = PLANNER.index("export function attachmentChipLabel")
    end = PLANNER.index("export function renderTaskPlan")
    esc_start = PLANNER.index("function escHtml(text)")
    esc = PLANNER[esc_start:PLANNER.index("\n}\n", esc_start) + 3]
    return (PLANNER[start:end] + "\n" + esc).replace("export ", "")


def test_a_failed_upload_is_marked_and_reported():
    body = PLANNER[PLANNER.index("const uploadFileToServer = async (file, node) => {"):PLANNER.index("const addAttachmentsToNode")]
    assert "if (!resp.ok) throw new Error('Upload failed');" in body

    start = PLANNER.index("const addAttachmentsToNode")
    add = PLANNER[start:start + 2000]
    assert "upload_failed: true" in add, "a failed upload leaves the chip looking attached"
    assert "could not be attached. Try again." in add, "a failed upload says nothing"


def test_the_chip_says_which_attachment_failed():
    body = PLANNER[PLANNER.index("hostEl.innerHTML = list.map((att, idx) => {"):PLANNER.index("hostEl.querySelectorAll('.tp-attach-remove')")]
    assert "attachmentChipLabel(att)" in body
    assert "(not uploaded)" in PLANNER


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed here")
def test_the_label(tmp_path):
    harness = tmp_path / "chip.js"
    harness.write_text(_HARNESS.replace("__CODE__", json.dumps(_label_source())))
    out = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=90, check=True)
    result = json.loads(out.stdout.strip().splitlines()[-1])

    assert result["file"] == {"kind": "File", "name": "report.pdf"}
    assert result["image"] == {"kind": "Image", "name": "shot.png"}
    assert result["failed"] == {"kind": "File", "name": "report.pdf (not uploaded)"}
    assert result["missing_name"] == {"kind": "File", "name": "attachment"}
    assert result["escaped"] == {"kind": "File", "name": "&lt;b&gt;x&lt;/b&gt;.txt (not uploaded)"}


_HARNESS = r"""
const vm = require('vm');
const code = __CODE__;
const sandbox = { String };
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(code + '\nglobalThis.f = attachmentChipLabel;', sandbox);
const f = sandbox.f;
console.log(JSON.stringify({
  file: f({ name: 'report.pdf', type: 'application/pdf' }),
  image: f({ name: 'shot.png', type: 'image/png' }),
  failed: f({ name: 'report.pdf', type: 'application/pdf', upload_failed: true }),
  missing_name: f({}),
  escaped: f({ name: '<b>x</b>.txt', upload_failed: true })
}));
"""
