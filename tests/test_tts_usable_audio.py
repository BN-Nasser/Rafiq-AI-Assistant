import sys
import types

# edge_tts is a heavy optional dependency; the helper under test never calls it.
sys.modules.setdefault("edge_tts", types.ModuleType("edge_tts"))

from agents.tools.voice.tts import usable_audio


def test_returns_path_for_real_audio(tmp_path):
    f = tmp_path / "voice.wav"
    f.write_bytes(b"RIFF" + b"\x00" * 64)
    assert usable_audio(str(f)) == str(f)


def test_rejects_missing_path(tmp_path):
    assert usable_audio(str(tmp_path / "nope.mp3")) is None


def test_rejects_empty_file(tmp_path):
    f = tmp_path / "empty.mp3"
    f.write_bytes(b"")
    assert usable_audio(str(f)) is None


def test_rejects_none():
    assert usable_audio(None) is None
