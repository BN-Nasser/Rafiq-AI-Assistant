"""Write a small JSON file in one step.

Several parts of Rafiq keep small JSON files that are read straight back (the
setup marker, the app config, saved settings). Writing one in place means an
interrupted write leaves a truncated file, and the next read treats it as
missing or invalid. ``write_json_atomic`` writes a sibling temp file, flushes it
to disk and replaces the original in one step, so a reader sees either the old
file or the new one, never half of either.
"""
import json
import os
import tempfile


def write_json_atomic(path, data, indent=2, private: bool = False) -> None:
    """Replace ``path`` with ``data`` as JSON in one step.

    Raises OSError when the file could not be written: a caller that reports
    success must not do so after a failed write. ``private`` keeps the new file
    readable only by its owner, for files that hold personal data.
    """
    target = os.fspath(path)
    directory = os.path.dirname(os.path.abspath(target))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(
        dir=directory,
        prefix=f".{os.path.basename(target)}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=indent, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        if private:
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
        os.replace(tmp, target)
        tmp = ""
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass
