"""The file guard's check and the read must look at the same file.

resolve_allowed() answers a question about a path; the caller then opens that
path. A symlink swapped in between the two steps would be followed. open_allowed()
opens with O_NOFOLLOW and verifies the descriptor it actually got, so a swap
cannot escape the allowed folders.

Synthetic files only.
"""
import os

import pytest

from utils import path_guard


@pytest.fixture
def roots(tmp_path):
    root = tmp_path / "uploads"
    root.mkdir()
    return root


def test_a_normal_file_is_readable(roots):
    f = roots / "data.csv"
    f.write_text("a,b\n1,2\n", encoding="utf-8")

    with path_guard.open_allowed(str(f), [roots]) as handle:
        assert handle.read() == b"a,b\n1,2\n"


def test_a_file_outside_the_root_is_refused(roots, tmp_path):
    outside = tmp_path / "secret.txt"
    outside.write_text("nope", encoding="utf-8")

    with pytest.raises(path_guard.PathNotAllowed):
        path_guard.open_allowed(str(outside), [roots])


def test_a_symlink_is_not_followed_at_open_time(roots, tmp_path, monkeypatch):
    """Simulates a swap: the guard is told the path is fine, then a symlink is there."""
    outside = tmp_path / "secret.txt"
    outside.write_text("nope", encoding="utf-8")
    link = roots / "link.txt"
    link.symlink_to(outside)

    # Pretend the check passed and handed back the path that is now a symlink.
    monkeypatch.setattr(path_guard, "resolve_allowed", lambda path, roots=None: link)

    with pytest.raises(path_guard.PathNotAllowed):
        path_guard.open_allowed(str(link), [roots])


def test_the_opened_file_is_rechecked_against_the_roots(roots, tmp_path, monkeypatch):
    """Even when the open succeeds, a descriptor outside the roots is refused."""
    outside = tmp_path / "secret.txt"
    outside.write_text("nope", encoding="utf-8")

    monkeypatch.setattr(path_guard, "resolve_allowed", lambda path, roots=None: outside)

    with pytest.raises(path_guard.PathNotAllowed):
        path_guard.open_allowed(str(outside), [roots])


def test_a_directory_is_refused(roots):
    with pytest.raises(path_guard.PathNotAllowed):
        path_guard.open_allowed(str(roots), [roots])


def test_a_missing_file_is_refused(roots):
    with pytest.raises(path_guard.PathNotAllowed):
        path_guard.open_allowed(str(roots / "gone.csv"), [roots])


def test_a_nul_byte_is_refused(roots):
    with pytest.raises(path_guard.PathNotAllowed):
        path_guard.open_allowed(str(roots / "a\x00b.csv"), [roots])


def test_the_descriptor_is_closed_when_the_check_fails(roots, tmp_path, monkeypatch):
    """A refused open must not leak a file descriptor."""
    outside = tmp_path / "secret.txt"
    outside.write_text("nope", encoding="utf-8")
    monkeypatch.setattr(path_guard, "resolve_allowed", lambda path, roots=None: outside)

    before = len(os.listdir("/proc/self/fd"))
    for _ in range(5):
        with pytest.raises(path_guard.PathNotAllowed):
            path_guard.open_allowed(str(outside), [roots])
    after = len(os.listdir("/proc/self/fd"))

    assert after <= before
