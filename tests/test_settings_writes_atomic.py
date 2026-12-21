"""Two small settings files are replaced in one step, never truncated.

The onboarding marker and the WhatsApp pause switch were written in place. An
interrupted write left a truncated file: for the marker that reads as
"onboarding not done", which sends the user back through setup, and the pause
switch's fixed temp name was shared between concurrent calls.
"""
import asyncio
import json
import os

import pytest

from config.routes import onboarding as onb
from utils import contact_groups as cg


@pytest.fixture()
def marker(tmp_path, monkeypatch):
    path = tmp_path / "SETUP_COMPLETE.json"
    monkeypatch.setattr(onb, "_setup_file", lambda: path)
    return path


@pytest.fixture()
def settings(tmp_path):
    return tmp_path / "whatsapp_settings.json"


def test_the_marker_is_written_and_readable(marker):
    assert asyncio.run(onb.complete_onboarding()) == {"status": "success"}
    data = json.loads(marker.read_text(encoding="utf-8"))
    assert data["ui_complete"] is True


def test_an_interrupted_marker_write_keeps_the_previous_marker(marker, monkeypatch):
    marker.write_text(json.dumps({"status": "complete", "ui_complete": False}), encoding="utf-8")
    before = marker.read_bytes()

    def refuse(src, dst):
        raise OSError("read-only file system")

    monkeypatch.setattr(onb.os, "replace", refuse)
    with pytest.raises(OSError):
        asyncio.run(onb.complete_onboarding())

    assert marker.read_bytes() == before, "the previous marker must survive"
    assert [n for n in os.listdir(marker.parent) if n.endswith(".tmp")] == []


def test_the_pause_switch_is_written_atomically(settings):
    assert cg.set_paused(True, path=settings) is True
    assert json.loads(settings.read_text(encoding="utf-8"))["paused"] is True
    assert [n for n in os.listdir(settings.parent) if n.endswith(".tmp")] == []


def test_an_interrupted_pause_write_keeps_the_old_settings(settings, monkeypatch):
    cg.set_paused(True, path=settings)
    before = settings.read_text(encoding="utf-8")

    def refuse(src, dst):
        raise OSError("read-only file system")

    monkeypatch.setattr(cg.os, "replace", refuse)
    with pytest.raises(OSError):
        cg.set_paused(False, path=settings)

    assert settings.read_text(encoding="utf-8") == before
    assert [n for n in os.listdir(settings.parent) if n.endswith(".tmp")] == []
    assert cg.replies_paused(path=settings) is True
