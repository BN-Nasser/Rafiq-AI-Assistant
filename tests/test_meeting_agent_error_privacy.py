"""Meeting creation says what failed, never in the provider's words.

The chat reply and the pipeline log are read by the user. A Zoom, Google or
computer-use error can quote an account, a request or a link, so those lines
carry plain sentences and the log keeps the exception class.
"""
import asyncio
import logging
import sys
import types

# The meeting module pulls in chromadb and sentence-transformers at import
# time. They are not installed in the offline test environment, and this test
# never touches them, so they are stubbed just far enough to import. The stubs
# are removed again straight away: other test modules must see what they saw
# before.
_STUBBED = ("chromadb", "chromadb.config", "sentence_transformers")
_saved = {name: sys.modules.get(name) for name in _STUBBED}
for _name in _STUBBED:
    sys.modules[_name] = types.ModuleType(_name)
sys.modules["chromadb"].config = sys.modules["chromadb.config"]
sys.modules["chromadb.config"].Settings = object
sys.modules["chromadb"].PersistentClient = object
sys.modules["chromadb"].Client = object
sys.modules["sentence_transformers"].SentenceTransformer = object

import agents.computer_use_agent.agent as cu_agent
import agents.meeting_agent.agent as meeting_agent
import agents.meeting_agent.core as meeting_core
import agents.tools.google.calendar_tool as cal_module
import agents.tools.zoom.zoom_tool as zoom_module

for _name in _STUBBED:
    if _saved[_name] is None:
        sys.modules.pop(_name, None)
    else:
        sys.modules[_name] = _saved[_name]

SECRET = "account owner someone@example.com token ya29.secret"


def _run(user_input):
    state = {"user_input": user_input, "uploaded_files": [], "file_content": ""}
    result = asyncio.run(meeting_agent.run(state))
    actions = [e.get("current_action", "") for e in state.get("pipeline_log", [])]
    return result, actions


def _fallback(monkeypatch, raises=None, reply="ok"):
    async def fake_run(state):
        if raises:
            raise raises
        return {"chat_reply": reply}

    monkeypatch.setattr(cu_agent, "run_agent", fake_run)


def test_zoom_failure_is_named_without_its_text(monkeypatch, caplog):
    class _Zoom:
        def __init__(self, *a, **k):
            pass

        def create_meeting(self, **kwargs):
            return {"error": SECRET}

    monkeypatch.setattr(zoom_module, "ZoomTool", _Zoom)
    _fallback(monkeypatch)
    with caplog.at_level(logging.DEBUG):
        result, actions = _run("اعمل ميتنج زوم الساعه 5")
    assert "Zoom failed. Falling back to browser..." in actions
    assert SECRET not in " ".join(actions)
    assert SECRET not in result.get("chat_reply", "")
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert SECRET not in logged
    assert "RuntimeError" in logged


def test_google_meet_failure_is_named_without_its_text(monkeypatch, caplog):
    async def boom(**kwargs):
        raise RuntimeError(SECRET)

    monkeypatch.setattr(cal_module, "create_calendar_event", boom)
    _fallback(monkeypatch)
    with caplog.at_level(logging.DEBUG):
        result, actions = _run("اعمل اجتماع google meet الساعه 5")
    assert "Google Meet failed. Falling back to browser..." in actions
    assert SECRET not in " ".join(actions)
    assert SECRET not in result.get("chat_reply", "")
    assert SECRET not in " ".join(r.getMessage() for r in caplog.records)


def test_the_last_resort_reply_is_a_plain_sentence(monkeypatch, caplog):
    class _Zoom:
        def __init__(self, *a, **k):
            pass

        def create_meeting(self, **kwargs):
            return {"error": SECRET}

    monkeypatch.setattr(zoom_module, "ZoomTool", _Zoom)
    _fallback(monkeypatch, raises=RuntimeError(SECRET))
    with caplog.at_level(logging.DEBUG):
        result, _ = _run("اعمل ميتنج زوم الساعه 5")
    assert result["chat_reply"] == "عذراً، حدث خطأ أثناء إنشاء الاجتماع. حاول مرة أخرى."
    assert SECRET not in result["chat_reply"]
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert SECRET not in logged
    assert "RuntimeError" in logged


def _bare_agent():
    agent = meeting_core.MeetingAgent.__new__(meeting_core.MeetingAgent)
    return agent


def test_transcript_failure_is_a_plain_sentence(monkeypatch, caplog):
    class _Raising:
        def extract(self, text):
            raise ValueError(SECRET)

    monkeypatch.setattr(meeting_core, "db_create_meeting", lambda *a, **k: "mid")
    monkeypatch.setattr(meeting_core, "db_update_meeting", lambda *a, **k: None)
    agent = _bare_agent()
    agent.extractor = _Raising()
    with caplog.at_level(logging.DEBUG):
        result = agent.process_transcript("نص الاجتماع")
    assert result.error == "could not process the transcript"
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert SECRET not in logged
    assert "ValueError" in logged


def test_audio_failure_is_a_plain_sentence(monkeypatch, caplog):
    class _Proc:
        def prepare_from_bytes(self, data, suffix=""):
            raise RuntimeError(SECRET)

        def cleanup(self):
            pass

    monkeypatch.setattr(meeting_core, "db_create_meeting", lambda *a, **k: "mid")
    monkeypatch.setattr(meeting_core, "db_update_meeting", lambda *a, **k: None)
    monkeypatch.setattr(meeting_core, "AudioProcessor", _Proc)
    agent = _bare_agent()
    with caplog.at_level(logging.DEBUG):
        result = agent.process_audio_bytes(b"not really audio", ".wav")
    assert result.error == "could not process the recording"
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert SECRET not in logged
    assert "RuntimeError" in logged


def test_the_agent_reply_shows_the_plain_sentence(monkeypatch):
    class _Result:
        ok = False
        error = "could not process the transcript"
        minutes = None
        export = None

    class _Agent:
        def __init__(self, *a, **k):
            pass

        def process_transcript(self, text, title=""):
            return _Result()

    monkeypatch.setattr(meeting_agent, "MeetingAgent", _Agent)
    state = {"user_input": "لخص الاجتماع", "uploaded_files": [],
             "file_content": "نص الاجتماع"}
    result = asyncio.run(meeting_agent.run(state))
    assert result["chat_reply"] == "❌ فشل في معالجة الاجتماع: could not process the transcript"
