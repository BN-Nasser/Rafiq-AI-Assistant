"""The onboarding reset reported success whatever happened.

Every failure in the handler was swallowed and the endpoint answered
{"status": "success"}, so a reset could claim success while the marker stayed
complete or could not even be read.
"""
import asyncio
import json

import config.routes.onboarding as onboarding_module


def _use(tmp_path, monkeypatch, name="SETUP_COMPLETE.json"):
    marker = tmp_path / name
    monkeypatch.setattr(onboarding_module, "_setup_file", lambda: marker)
    return marker


def _reset():
    return asyncio.run(onboarding_module.reset_onboarding())


def _status():
    return asyncio.run(onboarding_module.get_onboarding_status())


def test_reset_clears_the_ui_flag(tmp_path, monkeypatch):
    marker = _use(tmp_path, monkeypatch)
    marker.write_text(json.dumps({"ui_complete": True}), encoding="utf-8")

    out = _reset()

    assert out == {"status": "success", "changed": True, "still_complete": False}
    assert _status() == {"complete": False}


def test_reset_says_so_when_the_terminal_flag_still_reads_complete(tmp_path, monkeypatch):
    """A marker written by complete_onboarding keeps status: complete.

    The status endpoint counts that on its own, so the reset cannot make
    onboarding read as incomplete for such a marker. The answer says so
    instead of implying the wizard will open again.
    """
    marker = _use(tmp_path, monkeypatch)
    marker.write_text(json.dumps({"status": "complete", "ui_complete": True}), encoding="utf-8")

    out = _reset()

    assert out["status"] == "success"
    assert out["changed"] is True
    assert out["still_complete"] is True
    assert _status() == {"complete": True}


def test_reset_keeps_other_keys(tmp_path, monkeypatch):
    marker = _use(tmp_path, monkeypatch)
    marker.write_text(json.dumps({"ui_complete": True, "date": "2026-12-01", "note": "keep"}),
                      encoding="utf-8")

    _reset()

    data = json.loads(marker.read_text(encoding="utf-8"))
    assert data["ui_complete"] is False
    assert data["date"] == "2026-12-01"
    assert data["note"] == "keep"


def test_reset_with_no_marker_does_not_claim_a_change(tmp_path, monkeypatch):
    marker = _use(tmp_path, monkeypatch)

    out = _reset()

    assert out == {"status": "success", "changed": False}
    assert not marker.exists()


def test_an_unreadable_marker_is_an_error_not_a_success(tmp_path, monkeypatch):
    marker = _use(tmp_path, monkeypatch)
    marker.write_text("{not json", encoding="utf-8")

    out = _reset()

    assert out.status_code == 500
    body = json.loads(out.body)
    assert body["status"] == "error"
    assert "was not changed" in body["error"]
    # The broken file is left for a human to look at, not overwritten.
    assert marker.read_text(encoding="utf-8") == "{not json"


def test_a_failed_write_is_an_error(tmp_path, monkeypatch):
    marker = _use(tmp_path, monkeypatch)
    marker.write_text(json.dumps({"ui_complete": True}), encoding="utf-8")

    real_write = type(marker).write_text

    def _boom(self, *args, **kwargs):
        raise OSError("disk is read-only")

    monkeypatch.setattr(type(marker), "write_text", _boom, raising=False)

    out = _reset()

    assert out.status_code == 500
    assert "disk is read-only" in json.loads(out.body)["error"]
    monkeypatch.setattr(type(marker), "write_text", real_write, raising=False)


def test_complete_still_works(tmp_path, monkeypatch):
    _use(tmp_path, monkeypatch)

    out = asyncio.run(onboarding_module.complete_onboarding())

    assert out == {"status": "success"}
    assert _status() == {"complete": True}
