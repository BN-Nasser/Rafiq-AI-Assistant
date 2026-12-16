"""Confine client-supplied file paths to directories the app owns.

A route that opens a path taken from a request lets any caller make the server
read any local file. resolve_allowed() resolves symlinks and ".." first, then
requires the real path to sit inside an allowed root. Extra roots are an
explicit opt-in: RAFIQ_EXTRA_FILE_ROOTS (os.pathsep separated).
"""
import errno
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


def _inside_any(real_path, roots):
    for root in roots:
        try:
            Path(real_path).relative_to(Path(os.path.realpath(str(root))))
            return True
        except ValueError:
            continue
    return False


def open_allowed(path, roots=None, mode="rb"):
    """Open a file that resolve_allowed() accepts, without following a symlink.

    resolve_allowed() answers a question about a path; the caller then opens that
    path, and a symlink swapped in between the two steps would be followed. This
    opens with O_NOFOLLOW and then checks the descriptor that was actually
    opened, so the bytes read come from a file inside an allowed root.

    Callers that must hand a path onward (to a worker process, for example)
    still need resolve_allowed(); this is for the ones that read the file.
    """
    resolved = resolve_allowed(path, roots)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(str(resolved), flags)
    except OSError as e:
        if e.errno == errno.ELOOP:
            raise PathNotAllowed("File changed while it was being checked")
        raise PathNotAllowed(f"Could not open the file ({e.strerror})")

    try:
        if os.path.isdir("/proc/self/fd"):
            opened = os.path.realpath(f"/proc/self/fd/{fd}")
            if not _inside_any(opened, roots if roots is not None else allowed_roots()):
                raise PathNotAllowed("File is outside the folders Rafiq may read")
        return os.fdopen(fd, mode)
    except Exception:
        os.close(fd)
        raise
