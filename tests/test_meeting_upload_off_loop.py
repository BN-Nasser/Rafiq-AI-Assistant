import sys
import threading
import types

from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.routes.meeting as meeting_api
import utils.uploads as uploads


class _Minutes:
    def model_dump(self):
        return {"summary": "ok"}


class _Result:
    ok = True
    error = None
    minutes = _Minutes()
    export = types.SimpleNamespace(docx_path="a.docx", pdf_path="a.pdf")


def _build_client(monkeypatch, seen):
    class FakeAgent:
        def process_transcript(self, text, title=""):
            seen["thread"] = threading.current_thread()
            seen["text"] = text
            return _Result()

        def process_audio_bytes(self, data, file_extension=".wav", title=""):
            seen["thread"] = threading.current_thread()
            return _Result()

    # The real module pulls in sentence_transformers, which this env does not have.
    core_mod = types.ModuleType("agents.meeting_agent.core")
    core_mod.MeetingAgent = FakeAgent
    pkg_mod = types.ModuleType("agents.meeting_agent")
    pkg_mod.core = core_mod
    monkeypatch.setitem(sys.modules, "agents.meeting_agent", pkg_mod)
    monkeypatch.setitem(sys.modules, "agents.meeting_agent.core", core_mod)
    monkeypatch.setattr(uploads, "validate_extension", lambda name, exts: ".txt")

    async def fake_save(file, path, max_bytes):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("hello transcript")

    monkeypatch.setattr(uploads, "save_upload_stream", fake_save)

    app = FastAPI()
    app.include_router(meeting_api.router)
    return TestClient(app)


def test_transcript_upload_analyzes_off_the_event_loop(monkeypatch):
    seen = {}
    client = _build_client(monkeypatch, seen)
    r = client.post("/api/meeting/upload", files={"file": ("m.txt", b"hi", "text/plain")})
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert seen["thread"] is not threading.main_thread()
