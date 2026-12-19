"""The saved contact directory was written in place and read as empty when broken.

data/whatsapp_contacts.json holds the user's saved phone numbers. A failed
write left invalid JSON, load() turned that into an empty directory, and the
next sync wrote the empty directory over it.
"""
import json
import os
import stat

import pytest

import utils.contact_directory as cd


def _path(tmp_path):
    return tmp_path / "whatsapp_contacts.json"


def test_save_round_trips_and_is_private(tmp_path):
    p = _path(tmp_path)

    cd.save({"contacts": [{"id": "1@c.us", "name": "Sara", "number": "201000000001"}]}, path=p)

    assert json.loads(p.read_text(encoding="utf-8"))["contacts"][0]["name"] == "Sara"
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert [x.name for x in tmp_path.iterdir()] == ["whatsapp_contacts.json"]


def test_a_failed_save_keeps_the_previous_file(tmp_path, monkeypatch):
    p = _path(tmp_path)
    cd.save({"contacts": [{"id": "1@c.us", "name": "Sara", "number": "201000000001"}]}, path=p)
    before = p.read_text(encoding="utf-8")
    monkeypatch.setattr(cd.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))

    with pytest.raises(OSError):
        cd.save({"contacts": []}, path=p)

    assert p.read_text(encoding="utf-8") == before
    assert [x.name for x in tmp_path.iterdir()] == ["whatsapp_contacts.json"]


def test_an_unreadable_file_is_kept_and_reads_as_empty(tmp_path):
    p = _path(tmp_path)
    p.write_text("{not json", encoding="utf-8")

    data = cd.load(path=p)

    assert data == {"contacts": []}
    backups = [x.name for x in tmp_path.iterdir() if ".corrupt-" in x.name]
    assert len(backups) == 1
    assert (tmp_path / backups[0]).read_text(encoding="utf-8") == "{not json"


def test_only_one_copy_is_kept_across_loads(tmp_path):
    p = _path(tmp_path)
    p.write_text("{not json", encoding="utf-8")

    cd.load(path=p)
    cd.load(path=p)
    cd.load(path=p)

    backups = [x.name for x in tmp_path.iterdir() if ".corrupt-" in x.name]
    assert len(backups) == 1


def test_a_missing_file_is_not_an_error(tmp_path):
    assert cd.load(path=_path(tmp_path)) == {"contacts": []}
    assert list(tmp_path.iterdir()) == []


def test_a_saved_directory_survives_a_sync_apply_round_trip(tmp_path):
    p = _path(tmp_path)
    saved = {"contacts": [{"id": "1@c.us", "name": "Sara", "number": "201000000001"}]}
    cd.save(saved, path=p)

    loaded = cd.load(path=p)
    merged = cd.merge_new(loaded, [{"id": "2@c.us", "name": "Omar", "number": "201000000002"}])
    cd.save(merged["data"], path=p)

    names = [c["name"] for c in cd.load(path=p)["contacts"]]
    assert names == ["Sara", "Omar"]
