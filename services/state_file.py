"""Safe load/save for the small JSON state files Rafiq keeps in data/.

A state file that cannot be read must never be quietly replaced by defaults: the
file is the user's data (their board, their XP). Three cases are kept apart:

* the file is missing: first run, defaults, writable;
* the content is unreadable as state (not valid JSON, or not a JSON object):
  defaults, and the original is kept beside it as
  ``<name>.corrupt-<timestamp><suffix>`` so it can be recovered by hand;
* the file exists but cannot be read at all (permission, I/O): defaults in
  memory, and the store is marked read-only so nothing overwrites data that was
  never seen.

Writes go through a temporary file and ``os.replace``, so an interrupted write
cannot leave a half-written state file behind.
"""
import copy
import json
import logging
import os
import tempfile
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("Rafiq.StateFile")


def _backup_path(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    candidate = path.with_name(f"{path.stem}.corrupt-{stamp}{path.suffix}")
    n = 1
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}.corrupt-{stamp}-{n}{path.suffix}")
        n += 1
    return candidate


def load_state(path, default, label: str = "state"):
    """Return ``(state, writable)`` for a JSON state file. Never raises."""
    path = Path(path)
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return copy.deepcopy(default), True
    except OSError as e:
        logger.error(
            "%s: cannot read %s (%s). Using defaults in memory and refusing to "
            "save, so the existing file is left untouched.",
            label,
            path,
            e,
        )
        return copy.deepcopy(default), False

    problem = ""
    try:
        state = json.loads(raw)
    except ValueError as e:
        state = None
        problem = f"not valid JSON ({e})"
    else:
        if not isinstance(state, dict):
            problem = f"not a JSON object (found {type(state).__name__})"

    if problem:
        backup = _backup_path(path)
        try:
            path.replace(backup)
        except OSError as e:
            logger.error(
                "%s: %s is %s and could not be moved aside (%s). Refusing to save "
                "over it; starting from defaults in memory.",
                label,
                path,
                problem,
                e,
            )
            return copy.deepcopy(default), False
        logger.error(
            "%s: %s is %s. Kept the original as %s and started from defaults.",
            label,
            path,
            problem,
            backup,
        )
        return copy.deepcopy(default), True

    return state, True


def save_state(path, state, writable: bool = True, label: str = "state") -> bool:
    """Write state atomically. Returns True when it was written."""
    if not writable:
        logger.error(
            "%s: state is read-only for this session; not saving over a file that "
            "could not be read.",
            label,
        )
        return False

    path = Path(path)
    tmp = ""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        return True
    except OSError as e:
        logger.error("%s: could not save %s (%s)", label, path, e)
        return False
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
