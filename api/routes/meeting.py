"""
api/routes/meeting.py — Meeting endpoints.

Provides:
  POST /api/meeting/upload           — Upload & analyze a recorded meeting
  POST /api/meeting/jitsi/join       — Send bot to join a Jitsi meeting
  POST /api/meeting/jitsi/leave      — Pull bot out & get analysis
  GET  /api/meeting/jitsi/status     — Bot status (idle / recording / etc.)
"""
import asyncio

from fastapi import APIRouter, UploadFile, File, Request
from fastapi.responses import JSONResponse
import os
import uuid
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/meeting", tags=["meeting"])


# ═══════════════════════════════════════════════════════════════════════════════
#  Upload & Analyze Recording
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/upload")
async def api_meeting_upload(file: UploadFile = File(...), title: str = "Uploaded Meeting"):
    """Accept an audio file, pass it to MeetingAgent for analysis, and return minutes."""
    from utils.uploads import (
        MEETING_EXTS, TRANSCRIPT_EXTS, UploadTooLarge, UploadTypeNotAllowed,
        validate_extension, save_upload_stream,
    )
    try:
        ext = validate_extension(file.filename or "", MEETING_EXTS)
    except UploadTypeNotAllowed as e:
        return JSONResponse(status_code=400, content={"status": "error", "message": str(e)})

    save_dir = os.path.join("data", "uploads")
    os.makedirs(save_dir, exist_ok=True)
    filename = f"meeting_{uuid.uuid4().hex}{ext}"
    path = os.path.join(save_dir, filename)

    max_mb = int(os.environ.get("MAX_MEETING_UPLOAD_MB", "200"))
    try:
        await save_upload_stream(file, path, max_mb * 1024 * 1024)
    except UploadTooLarge as e:
        return JSONResponse(status_code=413, content={"status": "error", "message": str(e)})

    try:
        from agents.meeting_agent.core import MeetingAgent
        agent = MeetingAgent()
        if ext in TRANSCRIPT_EXTS:
            # Pasted/exported transcript: skip audio pipeline, extract minutes directly.
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                transcript_text = fh.read()
            # Transcription + diarization + LLM extraction block for minutes.
            result = await asyncio.to_thread(agent.process_transcript, transcript_text, title=title)
        else:
            with open(path, "rb") as fh:
                audio_bytes = fh.read()
            result = await asyncio.to_thread(
                agent.process_audio_bytes, audio_bytes, file_extension=ext, title=title
            )

        if result.ok:
            return JSONResponse({
                "status": "ok",
                "minutes": result.minutes.model_dump(),
                "export": {"docx": result.export.docx_path, "pdf": result.export.pdf_path}
            })
        else:
            return JSONResponse({"status": "error", "message": result.error})

    except Exception as e:
        logger.error("meeting upload failed (%s)", type(e).__name__)
        return JSONResponse(
            {"status": "error", "message": "The recording could not be processed."}
        )


# ═══════════════════════════════════════════════════════════════════════════════
#  Jitsi Bot — Join / Leave / Status
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/jitsi/join")
async def jitsi_bot_join(request: Request):
    """
    Send the Rafiq AI bot to join a Jitsi meeting room.

    Body JSON:
        room_url  (str, required): Full Jitsi room URL (e.g. https://meet.jit.si/my-room)
        name      (str, optional): Display name for the bot (default: "Rafiq AI 🤖")

    Returns session info with session_id for tracking.
    """
    data = await request.json()
    room_url = data.get("room_url", "").strip()
    display_name = data.get("name", "Rafiq AI 🤖")

    if not room_url:
        return JSONResponse(status_code=400, content={"error": "room_url is required"})

    # Normalize URL
    if not room_url.startswith("http"):
        room_url = f"https://meet.jit.si/{room_url}"

    try:
        from agents.tools.jitsi.bot import get_jitsi_bot
        bot = get_jitsi_bot()

        if bot.is_active:
            return JSONResponse(status_code=409, content={
                "error": "Bot is already in a meeting",
                "current": bot.get_status(),
            })

        session = await bot.join(room_url, display_name)
        logger.info(f"[API] Jitsi bot joined: {room_url} (session={session.session_id})")

        return {
            "status": "joined",
            "session_id": session.session_id,
            "room_url": room_url,
            "display_name": display_name,
            "message": f"✅ رفيق دخل الاجتماع: {room_url}",
        }
    except RuntimeError:
        return JSONResponse(
            status_code=409,
            content={"error": "The meeting bot is already in a meeting."},
        )
    except ImportError:
        return JSONResponse(status_code=500, content={
            "error": "The browser component the meeting bot needs is not installed.",
            "fix": "pip install playwright && playwright install chromium",
        })
    except Exception as e:
        logger.error("[API] Jitsi bot join error (%s)", type(e).__name__)
        return JSONResponse(
            status_code=500,
            content={"error": "The meeting bot could not join the meeting."},
        )


@router.post("/jitsi/leave")
async def jitsi_bot_leave(request: Request):
    """
    Pull the Rafiq bot out of the meeting, stop recording,
    and optionally analyze the recording.

    Body JSON:
        analyze (bool, optional): Whether to analyze recording (default: true)

    Returns meeting analysis results (minutes, decisions, action items).
    """
    data = await request.json() if request.headers.get("content-type") == "application/json" else {}
    analyze = data.get("analyze", True)

    try:
        from agents.tools.jitsi.bot import get_jitsi_bot
        bot = get_jitsi_bot()

        if not bot.is_active:
            return JSONResponse(status_code=404, content={"error": "No active meeting session"})

        result = await bot.leave(analyze=analyze)
        logger.info(f"[API] Jitsi bot left meeting (session={result.get('session_id')})")

        return {
            "status": "left",
            **result,
            "message": "✅ رفيق خرج من الاجتماع وجاري التحليل..." if analyze else "✅ رفيق خرج من الاجتماع",
        }
    except Exception as e:
        logger.error("[API] Jitsi bot leave error (%s)", type(e).__name__)
        return JSONResponse(
            status_code=500,
            content={"error": "The meeting bot could not leave the meeting."},
        )


@router.get("/jitsi/status")
async def jitsi_bot_status():
    """
    Get current Jitsi bot status.

    Returns state, duration, participant count, etc.
    """
    try:
        from agents.tools.jitsi.bot import get_jitsi_bot
        bot = get_jitsi_bot()
        return bot.get_status()
    except ImportError:
        return {"state": "unavailable", "error": "Playwright not installed"}
    except Exception as e:
        logger.error("[API] Jitsi bot status error (%s)", type(e).__name__)
        return {"state": "error", "error": "The meeting status could not be read."}
