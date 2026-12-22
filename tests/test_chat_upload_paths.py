"""A chat upload is stored inside the uploads folder, streamed, and capped.

The file name comes from the browser, so a name carrying a path must not decide
where the file lands, and a large upload must not be read whole into memory.
"""
import asyncio
import tempfile
from pathlib import Path

import pytest

from config.routes.chat import _store_chat_upload
from utils.uploads import UploadTooLarge


class FakeUpload:
    def __init__(self, filename, content=b"", size=None):
        self.filename = filename
        self.content = content
        self.size = len(content) if size is None else size
        self._pos = 0

    async def read(self, n=-1):
        if n is None or n < 0:
            chunk, self._pos = self.content[self._pos:], len(self.content)
            return chunk
        chunk = self.content[self._pos:self._pos + n]
        self._pos += len(chunk)
        return chunk


def _store(filename, content=b"data", max_bytes=1024 * 1024):
    uploads = Path(tempfile.mkdtemp()) / "uploads"
    uploads.mkdir()
    path = asyncio.run(
        _store_chat_upload(FakeUpload(filename, content), uploads, "job-1", max_bytes)
    )
    return uploads, Path(path)


def test_a_path_in_the_name_cannot_escape_the_uploads_folder():
    uploads, path = _store("../../evil.txt")
    assert path.parent == uploads
    assert path.name == "job-1_evil.txt"
    assert not (uploads.parent / "evil.txt").exists()
    assert path.read_bytes() == b"data"


def test_a_windows_path_name_keeps_only_the_file_name():
    _, path = _store("C:\\Users\\me\\notes.pdf")
    assert path.name == "job-1_notes.pdf"


def test_a_large_upload_is_streamed_to_disk_whole():
    content = b"x" * (3 * 1024 * 1024 + 7)
    _, path = _store("big.bin", content, max_bytes=10 * 1024 * 1024)
    assert path.read_bytes() == content


def test_an_upload_over_the_cap_is_refused_and_leaves_no_file():
    uploads = Path(tempfile.mkdtemp()) / "uploads"
    uploads.mkdir()
    with pytest.raises(UploadTooLarge):
        asyncio.run(
            _store_chat_upload(
                FakeUpload("big.bin", b"y" * 5000), uploads, "job-1", 1024
            )
        )
    assert list(uploads.iterdir()) == []
