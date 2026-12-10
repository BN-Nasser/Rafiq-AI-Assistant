import asyncio
import sys
import threading
import types

import pytest

from agents.tools.jitsi import bot as jb


class _FakeAgent:
    def process_audio_bytes(self, audio_bytes, file_extension=".wav", title=""):
        assert threading.current_thread() is not threading.main_thread(), "analysis must not run on the event loop"
        return types.SimpleNamespace(ok=False, error="fake")


def test_analysis_runs_off_event_loop(monkeypatch, tmp_path):
    fake_mod = types.ModuleType("agents.meeting_agent.core")
    fake_mod.MeetingAgent = _FakeAgent
    monkeypatch.setitem(sys.modules, "agents.meeting_agent.core", fake_mod)

    audio = tmp_path / "m.webm"
    audio.write_bytes(b"\x00" * 32)

    b = jb.JitsiBot()
    res = asyncio.run(b._analyze_recording(str(audio)))
    assert res["status"] == "error"


def test_join_does_not_claim_recording_when_setup_fails(monkeypatch):
    b = jb.JitsiBot()

    async def fake_launch(url, name):
        return None

    async def fake_start():
        return False

    async def noop():
        return None

    monkeypatch.setattr(b, "_launch_browser", fake_launch)
    monkeypatch.setattr(b, "_start_recording", fake_start)
    monkeypatch.setattr(b, "_monitor_loop", noop)

    session = asyncio.run(b.join("https://meet.jit.si/room"))
    assert session.state == jb.BotState.IN_MEETING
    assert session.error == "recording_unavailable"


def test_leave_reports_missing_recording(monkeypatch):
    b = jb.JitsiBot()
    b._session = jb.BotSession(room_url="https://meet.jit.si/room", state=jb.BotState.IN_MEETING)

    async def no_audio():
        return ""

    monkeypatch.setattr(b, "_stop_recording", no_audio)
    out = asyncio.run(b.leave(analyze=True))
    assert out["recorded"] is False
    assert out["recording_path"] == ""
    assert out["note"]
    assert out["analysis"] is None
