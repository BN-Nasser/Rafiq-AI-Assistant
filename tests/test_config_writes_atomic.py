"""Two more config files were written in place.

config/routes/config.json holds the channel settings, and data/scout/sources.json
holds the user's interests, trusted and blocked sources. An interrupted write
left invalid JSON behind, and the scout store then silently started from
defaults and overwrote the unreadable file on its next save, taking the user's
interests with it.
"""
import asyncio
import json

import config.routes.channels as channels_module
import agents.scout_agent.tools.source_manager_tool as source_module


class _Req:
    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


def _channels_config(tmp_path, monkeypatch):
    target = tmp_path / "config.json"
    monkeypatch.setattr(channels_module, "_config_path", lambda: target)
    return target


def test_channels_are_saved_atomically(tmp_path, monkeypatch):
    target = _channels_config(tmp_path, monkeypatch)
    target.write_text(json.dumps({"channels": {"telegram": True}, "other": "keep"}), encoding="utf-8")

    out = asyncio.run(channels_module.update_channels(_Req({"channels": {"telegram": False}})))

    saved = json.loads(target.read_text(encoding="utf-8"))
    assert out["status"] == "success"
    assert saved["channels"] == {"telegram": False}
    assert saved["other"] == "keep"
    assert [p.name for p in tmp_path.iterdir()] == ["config.json"]


def test_a_failed_channel_save_keeps_the_previous_file(tmp_path, monkeypatch):
    target = _channels_config(tmp_path, monkeypatch)
    target.write_text(json.dumps({"channels": {"telegram": True}}), encoding="utf-8")
    before = target.read_text(encoding="utf-8")

    # The write now goes through the shared writer, so that is where a disk
    # failure is injected; the property under test is unchanged.
    monkeypatch.setattr(
        channels_module, "write_json_atomic",
        lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")),
    )

    try:
        asyncio.run(channels_module.update_channels(_Req({"channels": {"telegram": False}})))
    except OSError:
        pass
    else:
        raise AssertionError("a failed save must not report success")

    assert target.read_text(encoding="utf-8") == before
    assert [p.name for p in tmp_path.iterdir()] == ["config.json"]


def _sources(tmp_path, monkeypatch):
    target = tmp_path / "sources.json"
    monkeypatch.setattr(source_module, "SOURCES_FILE", str(target))
    monkeypatch.setattr(source_module.os, "makedirs", lambda *a, **k: None)
    return target


def test_interests_are_saved_atomically(tmp_path, monkeypatch):
    target = _sources(tmp_path, monkeypatch)

    tool = source_module.SourceManagerTool()
    tool.set_interests_config(["AI", "Design"], 5)

    saved = json.loads(target.read_text(encoding="utf-8"))
    assert saved["interests"] == ["AI", "Design"]
    assert saved["max_topics"] == 5
    assert [p.name for p in tmp_path.iterdir()] == ["sources.json"]


def test_an_unreadable_sources_file_is_kept_and_reported(tmp_path, monkeypatch):
    target = _sources(tmp_path, monkeypatch)
    target.write_text("{broken", encoding="utf-8")

    tool = source_module.SourceManagerTool()

    assert tool.load_error
    backups = [p.name for p in tmp_path.iterdir() if ".corrupt-" in p.name]
    assert len(backups) == 1
    assert (tmp_path / backups[0]).read_text(encoding="utf-8") == "{broken"


def test_an_unreadable_file_that_cannot_be_copied_is_not_overwritten(tmp_path, monkeypatch):
    target = _sources(tmp_path, monkeypatch)
    target.write_text("{broken", encoding="utf-8")
    monkeypatch.setattr(source_module.shutil, "copy2",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("no space")))

    tool = source_module.SourceManagerTool()
    tool.set_interests_config(["AI"], 3)

    assert target.read_text(encoding="utf-8") == "{broken"
    assert tool._save() is False


def test_a_failed_save_reports_false(tmp_path, monkeypatch):
    target = _sources(tmp_path, monkeypatch)
    tool = source_module.SourceManagerTool()
    tool.set_interests_config(["AI"], 3)
    monkeypatch.setattr(source_module.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))

    assert tool._save() is False
    assert json.loads(target.read_text(encoding="utf-8"))["interests"] == ["AI"]
