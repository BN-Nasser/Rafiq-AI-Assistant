from pathlib import Path
import json
import os
import tempfile
from datetime import datetime

from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter()


def _write_marker(path: Path, data: dict) -> None:
    """Replace the setup marker in one step.

    Writing it in place meant an interrupted write left a truncated marker, and
    the status endpoint reads a truncated marker as "onboarding not done", which
    sends the user back through setup.
    """
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        tmp = ""
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _setup_file() -> Path:
    """The setup marker this module reads and writes."""
    return Path(__file__).resolve().parent / "SETUP_COMPLETE.json"


@router.get("/api/onboarding/status")
async def get_onboarding_status():
    setup_file = _setup_file()
    if not setup_file.exists():
        return {"complete": False}

    with open(setup_file, encoding="utf-8") as f:
        try:
            data = json.load(f)
            # Consider it complete if either UI says complete or terminal setup is complete
            is_complete = data.get("ui_complete", False) or data.get("status") == "complete"
            return {"complete": is_complete}
        except Exception:
            return {"complete": False}


@router.post("/api/onboarding/complete")
async def complete_onboarding():
    setup_file = _setup_file()

    data = {"status": "complete", "date": datetime.now().isoformat(), "ui_complete": True}

    if setup_file.exists():
        with open(setup_file, "r", encoding="utf-8") as f:
            try:
                existing = json.load(f)
                existing.update(data)
                data = existing
            except Exception:
                # An unreadable marker is replaced by a valid one below.
                pass

    _write_marker(setup_file, data)

    return {"status": "success"}


@router.post("/api/onboarding/reset")
async def reset_onboarding():
    """Turns the onboarding marker off, and only says so once it is off.

    Every failure used to be swallowed and answered with status success, so a
    reset could report success while onboarding stayed complete.
    """
    setup_file = _setup_file()
    if not setup_file.exists():
        # Nothing recorded, so onboarding already reads as incomplete.
        return {"status": "success", "changed": False}

    try:
        raw = setup_file.read_text(encoding="utf-8")
        data = json.loads(raw)
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "error": f"Could not read {setup_file.name}: {e}. Onboarding state was not changed.",
            },
        )

    if not isinstance(data, dict):
        data = {}
    data["ui_complete"] = False

    try:
        setup_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError as e:
        return JSONResponse(
            status_code=500,
            content={"status": "error", "error": f"Could not write {setup_file.name}: {e}"},
        )

    # Read it back: the answer is the state of the file, not the intent.
    try:
        check = json.loads(setup_file.read_text(encoding="utf-8"))
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"status": "error", "error": f"Wrote {setup_file.name} but could not read it back: {e}"},
        )

    # The status endpoint treats a terminal setup marker ("status": "complete")
    # as complete on its own, so clearing ui_complete does not necessarily make
    # onboarding read as incomplete. That is reported rather than hidden; what
    # a reset should cover is a product decision, not one to make here.
    still_complete = bool(check.get("ui_complete", False)) or check.get("status") == "complete"
    return {"status": "success", "changed": True, "still_complete": still_complete}
