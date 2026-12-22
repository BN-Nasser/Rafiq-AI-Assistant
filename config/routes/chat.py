import logging
import asyncio
import os
from pathlib import Path
import uuid
import json
from fastapi import Request, Form, UploadFile, File, BackgroundTasks
from fastapi.responses import JSONResponse, FileResponse
from sse_starlette.sse import EventSourceResponse
from graph.pipeline import get_pipeline
from config.routes.runtime import jobs, run_pipeline_task
from utils.webhook_auth import verify_browser_origin

logger = logging.getLogger("Rafiq.Server")

from fastapi import APIRouter

router = APIRouter()

async def process_whatsapp_message(payload):
    from integrations.channel_adapter import from_whatsapp, send_response, send_typing, materialize_whatsapp_uploads
    from graph.pipeline import get_pipeline
    import asyncio
    
    std_input = from_whatsapp(payload)

    # Master switch: when replies are paused, nothing is answered (owner included)
    from utils.contact_groups import replies_paused
    if replies_paused():
        logger.info("[WhatsApp] Replies are paused; message not answered.")
        return
    
    # Security: Only reply to the configured owner
    owner_number = os.environ.get("WHATSAPP_OWNER_NUMBER", "")
    sender_number = payload.get("senderNumber") or std_input.sender_id
    group_persona = None
    # The owner (env) is always allowed. When no owner is set, only
    # group-approved contacts get replies (deny by default).
    if not (owner_number and sender_number.startswith(owner_number)):
        # Contact groups with "reply" ON may also get replies (OFF by default, owner always allowed)
        from utils.contact_groups import sender_may_reply, persona_for_sender
        if sender_may_reply(sender_number):
            group_persona = persona_for_sender(sender_number)
        else:
          logger.info(f"[WhatsApp] Ignored message from unauthorized sender: {std_input.sender_id} (number: {sender_number})")
          return
    
    typing_active = True
    async def keep_typing():
        while typing_active:
            await send_typing("whatsapp", std_input.sender_id)
            await asyncio.sleep(4)
            
    typing_task = asyncio.create_task(keep_typing())
    
    try:
        materialize_whatsapp_uploads(std_input)
        
        # Handle Voice Messages (STT)
        if std_input.is_voice and std_input.has_files:
            from agents.tools.voice.stt import transcribe_audio
            from integrations.channel_adapter import _normalize_reply_text
            voice_file = std_input.files[0] if std_input.files else None
            if voice_file and isinstance(voice_file, str) and os.path.exists(voice_file):
                try:
                    logger.info(f"[WhatsApp] Starting STT for: {voice_file}")
                    text = transcribe_audio(voice_file)
                    std_input.user_input = text
                    logger.info(
                        "[WhatsApp] Voice note transcribed (%d characters)",
                        len(text or ""),
                    )
                    
                    # Fix: Treat transcribed voice as pure text, not a file upload
                    std_input.has_files = False
                    std_input.files = []
                except Exception as stt_err:
                    logger.error(f"[WhatsApp] STT Error: {stt_err}")
        
        # Handle empty messages with files or truly empty messages
        user_msg = (std_input.user_input or "").strip()
        if not user_msg and std_input.has_files:
            user_msg = "Describe or analyze the uploaded media/file."
        
        if not user_msg:
            # Ignore truly empty messages to prevent LLM errors
            return

        from graph.state_factory import create_initial_state
        pipeline_exec = get_pipeline()
        initial_state = create_initial_state(
            user_input=user_msg,
            sender_id=std_input.sender_id,
            channel="whatsapp",
            has_files=std_input.has_files,
            uploaded_files=std_input.files,
            is_voice_call=std_input.is_voice
        )
        if group_persona:
            # Reply-ON group member: that group's personality/name, and the owner's profile stays untouched
            initial_state["group_persona"] = group_persona
        result = await pipeline_exec.ainvoke(initial_state)
        
        # Voice output (TTS) if input was voice
        if std_input.is_voice:
            try:
                from agents.tools.voice.tts import text_to_speech, usable_audio
                from integrations.channel_adapter import _normalize_reply_text
                import uuid
                
                reply_text = result.get("chat_reply", "")
                if isinstance(reply_text, (list, dict)):
                    reply_text = _normalize_reply_text(reply_text)
                reply_text = (reply_text or "").strip()
                
                if reply_text and len(reply_text) > 5:
                    BASE_DIR = Path(__file__).resolve().parent.parent
                    reports_dir = BASE_DIR / "data" / "reports"
                    reports_dir.mkdir(parents=True, exist_ok=True)
                    voice_reply_path = str(reports_dir / f"wa_reply_{uuid.uuid4().hex}.mp3")
                    pref_voice = result.get("preferred_voice", "default")
                    
                    saved = await text_to_speech(reply_text, voice_reply_path, voice_profile=pref_voice)

                    # Use the path the engine actually wrote: it may differ (.wav vs .mp3)
                    ready = usable_audio(saved)
                    if ready:
                        result["voice_reply_path"] = ready
                        logger.info(f"[WhatsApp] TTS OK: {os.path.getsize(ready)} bytes")
                    else:
                        logger.warning("[WhatsApp] TTS produced no audio file, sending text only")
                else:
                    logger.warning(
                        "[WhatsApp] Reply too short for TTS (%d characters)",
                        len(reply_text or ""),
                    )
            except Exception as tts_err:
                logger.error(f"[WhatsApp] TTS Error: {tts_err}")

        # Fallback: if reply is empty, send a helpful message instead of silence
        reply = result.get("chat_reply", "")
        if isinstance(reply, str):
            reply = reply.strip()
        if not reply:
            result["chat_reply"] = "عذراً، لم أتمكن من معالجة طلبك حالياً. هل يمكنك إعادة صياغته؟"
        
        await send_response(result, "whatsapp", std_input.sender_id)
        
    except Exception as e:
        print(f"[WhatsApp] Processing error: {e}")
    finally:
        typing_active = False
        typing_task.cancel()


@router.post("/api/chat/whatsapp")
async def chat_whatsapp_endpoint(request: Request, background_tasks: BackgroundTasks):
    # The WhatsApp bridge that feeds this endpoint runs on this machine and
    # sends no Origin header, so it is unaffected. A web page posting here from
    # another origin is refused before its body is read or dispatched: without
    # this, a visited page could hand the assistant a message and choose the
    # sender it appears to come from.
    verify_browser_origin(request, "chat/whatsapp")
    data = await request.json()

    background_tasks.add_task(process_whatsapp_message, data)

    return {"status": "processing"}

@router.post("/api/tts")
async def tts_endpoint(request: Request):
    """Server-side TTS for the voice call UI. Returns audio/mpeg."""
    import uuid as _uuid
    data = await request.json()
    text = (data.get("text") or "").strip()
    lang = data.get("lang", "ar")
    pref_voice = data.get("voice_profile", "default")

    if not text:
        return JSONResponse(status_code=400, content={"error": "No text"})

    try:
        from agents.tools.voice.tts import text_to_speech
        BASE_DIR = Path(__file__).resolve().parent.parent
        reports_dir = BASE_DIR / "data" / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        out = str(reports_dir / f"tts_{_uuid.uuid4().hex}.mp3")
        result = await text_to_speech(text, out, lang=lang, voice_profile=pref_voice)
        if result and os.path.exists(result) and os.path.getsize(result) > 0:
            return FileResponse(result, media_type="audio/mpeg")
        return JSONResponse(status_code=500, content={"error": "TTS failed"})
    except Exception:
        # The exception text can quote the text being spoken, and the page
        # shows this field, so only the category goes to the log.
        logger.error("[TTS API] Error: %s", "speech synthesis failed")
        return JSONResponse(
            status_code=500,
            content={"error": "The voice reply could not be produced."},
        )


async def _store_chat_upload(file, uploads_dir, job_id: str, max_bytes: int) -> str:
    """Save one chat upload under its job id and return the stored path.

    The file name comes from the browser, so it is reduced to its last part
    first: a name carrying a path would otherwise write outside the uploads
    folder. The bytes are streamed with a cap instead of being read whole, so a
    large upload cannot exhaust memory.
    """
    from utils.uploads import sanitize_filename, save_upload_stream

    safe_name = sanitize_filename(file.filename or "upload")
    dest = Path(uploads_dir) / f"{job_id}_{safe_name}"
    await save_upload_stream(file, dest, max_bytes)
    return str(dest)


@router.post("/api/chat")
async def chat_endpoint(
    background_tasks: BackgroundTasks,
    title: str = Form(""),
    session_id: str = Form(""),
    is_voice_call: str = Form(""),
    preferred_voice: str = Form(None),
    files: list[UploadFile] = File(None),
    local_paths: list[str] = Form(None)
):
    job_id = str(uuid.uuid4())
    voice_flag = is_voice_call.lower() in ("true", "1", "yes") if is_voice_call else False
    # No message text here: the log outlives the conversation.
    logger.info(
        "[Chat] New request: %d file(s), voice=%s",
        len(files) if files else 0,
        voice_flag,
    )
    
    # Process files if any
    uploaded_files = []
    if files:
        # Need to ensure uploads dir exists
        from config.config import get_uploads_dir
        from utils.uploads import UploadTooLarge
        uploads_dir = get_uploads_dir()
        # Chat takes documents, images and voice notes, so the cap is generous;
        # it exists so a huge upload is refused instead of read whole into
        # memory.
        max_mb = int(os.environ.get("MAX_CHAT_UPLOAD_MB", "100"))
        for f in files:
            if not f.filename:
                continue
            if f.size is not None and f.size <= 0:
                continue
            try:
                stored_path = await _store_chat_upload(
                    f, uploads_dir, job_id, max_mb * 1024 * 1024
                )
            except UploadTooLarge:
                return JSONResponse(
                    status_code=413,
                    content={"error": f"File too large (max {max_mb} MB)"},
                )
            uploaded_files.append(stored_path)

            # Auto-detect voice recordings from Web UI
            if f.filename.lower().endswith((".webm", ".ogg", ".mp3", ".wav", ".m4a")):
                voice_flag = True
                
    if local_paths:
        from utils.path_guard import PathNotAllowed, resolve_allowed
        for p in local_paths:
            try:
                uploaded_files.append(str(resolve_allowed(p)))
            except PathNotAllowed as e:
                logger.warning("[Chat] Ignored local path outside allowed folders: %s", e)

    # Transcribe voice audio files before pipeline (like WhatsApp/Telegram)
    user_text = title
    if voice_flag and uploaded_files:
        try:
            from agents.tools.voice.stt import transcribe_audio
            for fpath in uploaded_files:
                if fpath.lower().endswith((".webm", ".ogg", ".mp3", ".wav", ".m4a")):
                    logger.info("[WebUI] Transcribing the voice note")
                    transcribed = transcribe_audio(fpath)
                    if transcribed and transcribed.strip():
                        user_text = transcribed.strip()
                        uploaded_files = [f for f in uploaded_files if f != fpath]
                        logger.info(
                            "[WebUI] Voice note transcribed (%d characters)",
                            len(user_text),
                        )
                    break
        except Exception as stt_err:
            logger.error(f"[WebUI] STT Error: {stt_err}")

    # Initial State
    from graph.state_factory import create_initial_state
    state = create_initial_state(
        user_input=user_text,
        sender_id="web_user",
        channel="web",
        uploaded_files=uploaded_files,
        session_id=session_id or "default_session",
        is_voice_call=voice_flag
    )
    if preferred_voice:
        state["preferred_voice"] = preferred_voice

    jobs[job_id] = {
        "status": "pending",
        "state": state,
        "reply": ""
    }
    
    # Run pipeline in background
    background_tasks.add_task(run_pipeline_task, job_id, state)
    
    return {"job_id": job_id, "status": "started", "type": "generation"}

@router.get("/api/status/{job_id}")
async def get_status(job_id: str):
    if job_id not in jobs:
        # The stream, not a bare 404: the page listens with EventSource, which
        # cannot read a JSON error body, so an unknown job (a restart wipes the
        # job table) used to look like a silent failure with no words for it.
        async def unknown_job():
            yield {
                "event": "done",
                "data": json.dumps({
                    "reply": (
                        "⚠️ **Run not found**\n\n"
                        "The server no longer knows about this run, most likely because it "
                        "restarted. The plan file shows what ran before that."
                    ),
                    "state": {},
                }),
            }

        return EventSourceResponse(unknown_job())
        
    async def event_generator():
        last_yielded_idx = 0
        while True:
            job = jobs.get(job_id)
            if not job:
                break
                
            status = job["status"]
            events = job.get("events", [])
            state = job.get("state", {})
            
            while last_yielded_idx < len(events):
                yield events[last_yielded_idx]
                last_yielded_idx += 1
                
            if status == "completed" or status == "error":
                # Ensure all events are flushed
                while last_yielded_idx < len(events):
                    yield events[last_yielded_idx]
                    last_yielded_idx += 1
                
            if status in ("completed", "failed"):
                # "failed" is a finished run too (the task runner sets it when a
                # run raises). It used to fall through both branches, so the
                # stream never closed and the page kept showing "Executing...".
                yield {
                    "event": "done",
                    "data": json.dumps({
                        "reply": job.get("reply", ""),
                        "state": {
                            "preferred_voice": state.get("preferred_voice"),
                            "report_path_word": state.get("report_path_word"),
                            "report_path_pdf": state.get("report_path_pdf"),
                            "briefing_report_word": state.get("briefing_report_word"),
                            "briefing_report_pdf": state.get("briefing_report_pdf"),
                            "report_data": state.get("report_data"),
                            "scout_articles": state.get("articles"),
                            "scout_field": state.get("scout_field"),
                            "max_results": state.get("max_results"),
                            "briefing_content": state.get("briefing_content"),
                            "briefing": state.get("briefing_content"),
                            "briefing_greeting": state.get("briefing_greeting"),
                            "briefing_tasks": state.get("briefing_tasks"),
                            "briefing_news": state.get("briefing_news"),
                            "file_content": state.get("file_content"),
                            "intent": state.get("intent"),
                            "router_thinking": state.get("router_thinking"),
                            "router_confidence": state.get("router_confidence"),
                            "auto_searched": state.get("auto_searched"),
                            "agent_queue": state.get("agent_queue"),
                            "email_results": state.get("email_results"),
                            "meeting_minutes": state.get("meeting_minutes"),
                            "meeting_export_paths": state.get("meeting_export_paths"),
                            "show_task_input": state.get("show_task_input"),
                            "requires_confirmation": state.get("requires_confirmation"),
                            "files": state.get("files"),
                            "presentation_result": state.get("presentation_result")
                        }
                    })
                }
                break
            elif status == "error":
                yield {
                    "event": "error",
                    "data": json.dumps({"message": job.get("error", "Unknown error")})
                }
                break
                
            await asyncio.sleep(0.5)

    return EventSourceResponse(event_generator())

@router.get("/api/download/{job_id}/{format}")
async def download_file(job_id: str, format: str):
    """
    In the real implementation, the job state would contain the actual path.
    For now, we fetch it from the job state.
    """
    job = jobs.get(job_id)
    if not job or "state" not in job:
        return JSONResponse(status_code=404, content={"error": "File not found"})
        
    state = job["state"]
    path = state.get(f"report_path_{format}")
    
    if not path or not os.path.exists(path):
        return JSONResponse(status_code=404, content={"error": "File not found on disk"})
        
    filename = os.path.basename(path)
    return FileResponse(path, filename=filename)
