"""Offline tests for utils/uploads.py (upload validation + streaming save)."""
import asyncio
import os

import pytest

from utils.uploads import (
    AUDIO_EXTS, DOC_EXTS, UploadTooLarge, UploadTypeNotAllowed,
    sanitize_filename, validate_extension, save_upload_stream,
)


class _FakeUpload:
    """Mimics starlette UploadFile's async read(n) interface."""

    def __init__(self, data: bytes, chunk: int = 3):
        self._data = data
        self._pos = 0
        self._chunk = chunk

    async def read(self, n: int = -1) -> bytes:
        if n < 0:
            n = len(self._data) - self._pos
        part = self._data[self._pos:self._pos + min(n, self._chunk)]
        self._pos += len(part)
        return part


def test_sanitize_filename_strips_paths_and_traversal():
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("a\\b\\..\\c.txt") == "c.txt"
    assert sanitize_filename("normal file.pdf") == "normal file.pdf"
    assert sanitize_filename("") == "upload"


def test_validate_extension_accepts_allowed():
    assert validate_extension("note.TXT", DOC_EXTS) == ".txt"
    assert validate_extension("rec.MP3", AUDIO_EXTS) == ".mp3"


def test_validate_extension_rejects_disallowed():
    with pytest.raises(UploadTypeNotAllowed):
        validate_extension("evil.exe", DOC_EXTS)
    with pytest.raises(UploadTypeNotAllowed):
        validate_extension("noext", AUDIO_EXTS)


def test_save_upload_stream_writes_all_bytes(tmp_path):
    data = os.urandom(10_000)
    dest = tmp_path / "f.bin"
    written = asyncio.run(save_upload_stream(_FakeUpload(data), dest, 10_000))
    assert written == len(data)
    assert dest.read_bytes() == data


def test_save_upload_stream_rejects_oversize_and_cleans_up(tmp_path):
    data = b"x" * 5000
    dest = tmp_path / "big.bin"
    with pytest.raises(UploadTooLarge):
        asyncio.run(save_upload_stream(_FakeUpload(data), dest, 1000))
    assert not dest.exists()
