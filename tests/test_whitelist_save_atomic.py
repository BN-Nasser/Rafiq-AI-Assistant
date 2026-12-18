"""The whitelist was written in place, so one bad write broke every endpoint.

data/whatsapp_whitelist.json holds the user's broadcast groups and their
send/reply permissions, and every whitelist route reads it. A crash or a full
disk during the write left invalid JSON, and from then on all of them failed.
The save now writes a temp file and replaces the real one in a single step.
"""
import json
import os
import stat

import api.routes.whatsapp as wa_module


def _use(tmp_path, monkeypatch):
    path = tmp_path / "whatsapp_whitelist.json"
    monkeypatch.setattr(wa_module, "WHITELIST_FILE", str(path))
    return path


def _data():
    return {"groups": [{"id": "g1", "name": "Family", "members": [{"id": "1@c.us"}],
                        "allow_send": True}]}


def test_a_save_round_trips(tmp_path, monkeypatch):
    path = _use(tmp_path, monkeypatch)

    wa_module._save_whitelist(_data())

    assert json.loads(path.read_text(encoding="utf-8")) == _data()
    assert not (tmp_path / "whatsapp_whitelist.json.tmp").exists()


def test_the_file_is_private(tmp_path, monkeypatch):
    path = _use(tmp_path, monkeypatch)

    wa_module._save_whitelist(_data())

    mode = stat.S_IMODE(os.stat(path).st_mode)
    assert mode == 0o600


def test_a_failed_dump_leaves_the_old_file_intact(tmp_path, monkeypatch):
    path = _use(tmp_path, monkeypatch)
    wa_module._save_whitelist(_data())
    before = path.read_text(encoding="utf-8")

    def _boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(wa_module.json, "dump", _boom)

    try:
        wa_module._save_whitelist({"groups": [{"id": "g2"}]})
    except OSError as e:
        assert "disk full" in str(e)
    else:
        raise AssertionError("a failed save must not report success")

    assert path.read_text(encoding="utf-8") == before
    assert not (tmp_path / "whatsapp_whitelist.json.tmp").exists()


def test_a_failed_replace_leaves_the_old_file_intact(tmp_path, monkeypatch):
    path = _use(tmp_path, monkeypatch)
    wa_module._save_whitelist(_data())
    before = path.read_text(encoding="utf-8")

    def _boom(*args, **kwargs):
        raise OSError("cannot replace")

    monkeypatch.setattr(wa_module.os, "replace", _boom)

    try:
        wa_module._save_whitelist({"groups": []})
    except OSError:
        pass
    else:
        raise AssertionError("a failed replace must not report success")

    assert path.read_text(encoding="utf-8") == before
    assert not (tmp_path / "whatsapp_whitelist.json.tmp").exists()


def test_loading_sees_what_was_saved(tmp_path, monkeypatch):
    _use(tmp_path, monkeypatch)

    wa_module._save_whitelist(_data())

    loaded = wa_module._load_whitelist()
    assert [g["name"] for g in loaded["groups"]] == ["Family"]
    assert loaded["groups"][0]["allow_send"] is True
