"""Confine client-supplied file paths to directories the app owns.

A route that opens a path taken from a request lets any caller make the server
read any local file. resolve_allowed() resolves symlinks and ".." first, then
requires the real path to sit inside an allowed root. Extra roots are an
explicit opt-in: RAFIQ_EXTRA_FILE_ROOTS (os.pathsep separated).
"""
import os
from pathlib import Path


class PathNotAllowed(ValueError):
    pass


def allowed_roots():
    from config.config import get_uploads_dir, get_reports_dir

    roots = [Path(get_uploads_dir()), Path(get_reports_dir())]
    for extra in os.environ.get("RAFIQ_EXTRA_FILE_ROOTS", "").split(os.pathsep):
        if extra.strip():
            roots.append(Path(extra.strip()))
    return [Path(os.path.realpath(r)) for r in roots]


def resolve_allowed(path, roots=None):
    """Return the real path if it is an existing file inside an allowed root."""
    if not path or "\x00" in str(path):
        raise PathNotAllowed("Invalid file path")
    real = Path(os.path.realpath(str(path)))
    for root in (roots if roots is not None else allowed_roots()):
        root = Path(os.path.realpath(str(root)))
        try:
            real.relative_to(root)
        except ValueError:
            continue
        if not real.is_file():
            raise PathNotAllowed("File not found")
        return real
    raise PathNotAllowed("File is outside the folders Rafiq may read")
