"""The descriptor check must never be skipped silently, on any platform.

Linux answers through /proc/self/fd, macOS through /dev/fd, Windows has neither.
Where a descriptor cannot be resolved, open_allowed() re-resolves the path and
says once that the weaker check is in use; it never opens without a post-open
containment check. Synthetic files only.
"""
import logging

import pytest

from utils import path_guard


@pytest.fixture
def roots(tmp_path):
    root = tmp_path / "uploads"
    root.mkdir()
    return root


def _outside(tmp_path):
    f = tmp_path / "secret.txt"
    f.write_text("nope", encoding="utf-8")
    return f


def test_a_supported_upload_still_opens_when_no_descriptor_fs_exists(roots, monkeypatch, caplog):
    """Windows-shaped: no /proc, no /dev/fd. Reading an allowed file must work."""
    f = roots / "data.csv"
    f.write_text("a,b\n1,2\n", encoding="utf-8")
    monkeypatch.setattr(path_guard, "_fd_real_path", lambda fd: None)
    monkeypatch.setattr(path_guard, "_WARNED_NO_FD_CHECK", False)

    with caplog.at_level(logging.WARNING, logger="Rafiq.PathGuard"):
        with path_guard.open_allowed(str(f), [roots]) as handle:
            assert handle.read() == b"a,b\n1,2\n"

    assert any("re-resolving the path" in r.getMessage() for r in caplog.records)


def test_the_fallback_still_refuses_a_path_that_now_resolves_outside(roots, tmp_path, monkeypatch):
    outside = _outside(tmp_path)
    monkeypatch.setattr(path_guard, "_fd_real_path", lambda fd: None)
    # The check passed, and by the time the file is open the path points outside.
    monkeypatch.setattr(path_guard, "resolve_allowed", lambda path, roots=None: outside)

    with pytest.raises(path_guard.PathNotAllowed):
        path_guard.open_allowed(str(outside), [roots])


def test_the_descriptor_check_is_used_when_it_is_available(roots, tmp_path, monkeypatch):
    """When a descriptor can be resolved, an outside target is refused outright."""
    inside = roots / "data.csv"
    inside.write_text("a,b\n", encoding="utf-8")
    monkeypatch.setattr(path_guard, "_fd_real_path", lambda fd: str(tmp_path / "secret.txt"))

    with pytest.raises(path_guard.PathNotAllowed):
        path_guard.open_allowed(str(inside), [roots])


def test_the_warning_is_only_logged_once(roots, monkeypatch, caplog):
    f = roots / "data.csv"
    f.write_text("a,b\n", encoding="utf-8")
    monkeypatch.setattr(path_guard, "_fd_real_path", lambda fd: None)
    monkeypatch.setattr(path_guard, "_WARNED_NO_FD_CHECK", False)

    with caplog.at_level(logging.WARNING, logger="Rafiq.PathGuard"):
        for _ in range(3):
            with path_guard.open_allowed(str(f), [roots]) as handle:
                handle.read()

    warnings = [r for r in caplog.records if "re-resolving the path" in r.getMessage()]
    assert len(warnings) == 1


def test_no_nofollow_support_does_not_crash(roots, monkeypatch):
    """Windows has no O_NOFOLLOW; the flag simply is not set there."""
    f = roots / "data.csv"
    f.write_text("a,b\n", encoding="utf-8")
    monkeypatch.setattr(path_guard.os, "O_NOFOLLOW", 0, raising=False)

    with path_guard.open_allowed(str(f), [roots]) as handle:
        assert handle.read() == b"a,b\n"
