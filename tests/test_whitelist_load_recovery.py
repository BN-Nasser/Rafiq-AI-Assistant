"""An unreadable WhatsApp groups file is kept, not silently replaced.

_load_whitelist read the file with no guard: a corrupt file made every
whitelist endpoint fail, and the only way out was editing the file by hand.
Now an unreadable file is copied aside before anything new is written, and a
file that cannot be read at all stops the request instead of starting empty.
"""
import json
import os

import pytest
from fastapi import HTTPException

from api.routes import whatsapp as wa


@pytest.fixture()
def whitelist_file(tmp_path, monkeypatch):
    path = tmp_path / "whatsapp_whitelist.json"
    monkeypatch.setattr(wa, "WHITELIST_FILE", str(path))
    return path


def test_a_valid_file_is_read_as_before(whitelist_file):
    whitelist_file.write_text(json.dumps({"groups": [{"name": "Family", "members": []}]}), encoding="utf-8")
    data = wa._load_whitelist()
    assert data["groups"][0]["name"] == "Family"
    assert "id" in data["groups"][0]
    assert "recovered" not in data


def test_a_corrupt_file_is_kept_and_reported(whitelist_file):
    garbage = '{"groups": [{"name": "Family"'
    whitelist_file.write_text(garbage, encoding="utf-8")

    data = wa._load_whitelist()

    assert data["groups"] == []
    assert data["recovered"] is True
    backups = [p for p in os.listdir(os.path.dirname(whitelist_file)) if ".corrupt-" in p]
    assert len(backups) == 1
    assert (whitelist_file.parent / backups[0]).read_text(encoding="utf-8") == garbage


def test_json_that_is_not_a_groups_object_is_treated_as_corrupt(whitelist_file):
    whitelist_file.write_text("[1, 2, 3]", encoding="utf-8")
    data = wa._load_whitelist()
    assert data["groups"] == [] and data["recovered"] is True


def test_a_file_that_cannot_be_read_stops_the_request(whitelist_file):
    whitelist_file.write_text('{"groups": []}', encoding="utf-8")
    os.chmod(whitelist_file, 0o000)
    try:
        with pytest.raises(HTTPException) as excinfo:
            wa._load_whitelist()
    finally:
        os.chmod(whitelist_file, 0o600)

    assert excinfo.value.status_code == 503
    assert "nothing was changed" in excinfo.value.detail
    assert json.loads(whitelist_file.read_text(encoding="utf-8")) == {"groups": []}
    assert [p for p in os.listdir(os.path.dirname(whitelist_file)) if ".corrupt-" in p] == []


def test_saving_after_a_corrupt_file_keeps_the_original_untouched(whitelist_file):
    garbage = "not json at all"
    whitelist_file.write_text(garbage, encoding="utf-8")
    wa._load_whitelist()

    wa._save_whitelist({"groups": []})

    backups = [p for p in os.listdir(os.path.dirname(whitelist_file)) if ".corrupt-" in p]
    assert (whitelist_file.parent / backups[0]).read_text(encoding="utf-8") == garbage
    assert json.loads(whitelist_file.read_text(encoding="utf-8")) == {"groups": []}
