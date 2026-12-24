from graph.state import GraphState
from agents.meeting_agent.core import MeetingAgent
from graph.agent_types.base import build_agent_event, RUNNING, DONE, ERROR
import datetime
import re
import logging

logger = logging.getLogger(__name__)

def emit(state: GraphState, step: str, status: str, action: str = ""):
    """Helper to push pipeline events to state."""
    event = build_agent_event(step, status, action)
    if "pipeline_log" not in state or state["pipeline_log"] is None:
        state["pipeline_log"] = []
    state["pipeline_log"].append(event)
    state["current_node"] = step
    state["current_action"] = action

async def run(state: GraphState) -> dict:
    """Meeting Agent Node — handles both meeting creation and transcript analysis."""
    
    user_input = state.get("user_input", "")
    uploaded_files = state.get("uploaded_files", [])
    file_content = state.get("file_content", "")
    
    # ── Detect intent: CREATE a meeting vs ANALYZE a recording ──
    create_keywords = [
        "اعمل", "أنشئ", "قم بعمل", "حجز", "ميتنج", "اجتماع", "meeting",
        "schedule", "create", "book", "zoom", "google meet", "لينك", "رابط",
        "الساعه", "الساعة", "اليوم", "غداً", "بكره", "بكرة",
    ]
    is_create_request = any(kw in user_input.lower() for kw in create_keywords) and not uploaded_files and not file_content
    
    if is_create_request:
        return await _handle_create_meeting(user_input, state)
    
    # ── Analysis flow (original logic) ──
    agent = MeetingAgent()
    
    audio_file = None
    for f in uploaded_files:
        if f.endswith(('.mp3', '.wav', '.m4a')):
            audio_file = f
            break
            
    if audio_file:
        import os
        with open(audio_file, "rb") as f:
            audio_bytes = f.read()
        _, ext = os.path.splitext(audio_file)
        result = agent.process_audio_bytes(audio_bytes, file_extension=ext, title=user_input or "Audio Meeting")
    elif file_content:
        result = agent.process_transcript(file_content, title=user_input or "Meeting Analysis")
    else:
        return {
            "current_step": "meeting",
            "chat_reply": "أحتاج إلى تسجيل صوتي أو نص اجتماع لتحليله. يمكنك رفع ملف صوتي أو كتابة نص الاجتماع.",
            "active_agents": ["Meeting Agent"]
        }
    
    if result.ok:
        minutes = result.minutes
        reply = f"✅ **تحليل الاجتماع:** {minutes.title}\n\n"
        reply += f"**الملخص:** {minutes.summary}\n\n"
        
        if minutes.decisions:
            reply += "**القرارات الرئيسية:**\n"
            for d in minutes.decisions:
                reply += f"- {d.decision}\n"
            reply += "\n"
            
        if minutes.action_items:
            reply += "**المهام:**\n"
            for a in minutes.action_items:
                reply += f"- {a.task} (المسؤول: {a.owner or 'غير محدد'}, الموعد: {a.deadline or 'غير محدد'})\n"
                
        exported = [p for p in (result.export.docx_path, result.export.pdf_path) if p]
        if exported:
            reply += "\n*ملفات التصدير: " + " | ".join(exported) + "*"
        else:
            reply += "\n*تعذّر إنشاء ملف التصدير، لكن التحليل أعلاه كامل.*"
    else:
        reply = f"❌ فشل في معالجة الاجتماع: {result.error}"

    return {
        "meeting_minutes": result.minutes.model_dump() if result.ok else None,
        "meeting_export_paths": {
            "docx": result.export.docx_path,
            "pdf": result.export.pdf_path
        } if result.ok else {},
        "current_step": "meeting",
        "chat_reply": reply,
        "active_agents": ["Meeting Agent"]
    }


async def _handle_create_meeting(user_input: str, state: GraphState) -> dict:
    """Create a Google Calendar meeting and return the link."""
    
    def _emit(status: str, action: str = ""):
        emit(state, "meeting", status, action)

    try:
        from agents.tools.google.calendar_tool import create_calendar_event
        
        # Parse time from Arabic/English input
        now = datetime.datetime.now()
        hour, minute = _parse_time_from_text(user_input, now)
        
        # Determine date
        if any(w in user_input for w in ["غداً", "غدا", "بكره", "بكرة", "tomorrow"]):
            meeting_date = now.date() + datetime.timedelta(days=1)
        else:
            meeting_date = now.date()
        
        start = datetime.datetime.combine(meeting_date, datetime.time(hour, minute))
        end = start + datetime.timedelta(hours=1)
        
        topic = "اجتماع" 
        # Try to extract a custom title
        for pattern in [r'ميتنج\s+(.+?)(?:\s+اليوم|\s+الساعه|\s+غداً|$)', r'اجتماع\s+(.+?)(?:\s+اليوم|\s+الساعه|\s+غداً|$)']: 
            m = re.search(pattern, user_input)
            if m and len(m.group(1).strip()) > 2:
                topic = m.group(1).strip()
                break
        
        # ─── EXECUTION ───────────────────────────────────────────────────
        is_zoom = "zoom" in user_input.lower() or "زوم" in user_input
        duration = 40 # default
        # Which step failed, named in plain words for the user; the provider's
        # own error text never goes into that line.
        step_label = "Zoom" if is_zoom else "Google Meet"
        
        try:
            if is_zoom:
                _emit(RUNNING, "Creating Zoom meeting via API...")
                from agents.tools.zoom.zoom_tool import ZoomTool
                zoom = ZoomTool()
                res = zoom.create_meeting(topic=topic or "Rafiq Meeting", start_time=start.isoformat(), duration=duration)
                
                if "error" in res:
                    # Zoom's own message can quote the account or the request,
                    # so it is not carried into a line the user reads.
                    logger.warning("Zoom API returned an error")
                    raise RuntimeError("Zoom API failed")
                    
                join_url = res.get("join_url")
                password = res.get("password", "")
                
                reply = f"تم إنشاء اجتماع Zoom بنجاح! ✅\n\n**الموضوع:** {res.get('topic')}\n**الرابط:** {join_url}"
                if password:
                    reply += f"\n**كلمة المرور:** `{password}`"
                
                # --- SYNC TO CALENDAR ---
                try:
                    _emit(RUNNING, "Syncing Zoom meeting to Google Calendar...")
                    from agents.tools.google.calendar_tool import create_calendar_event
                    cal_res = await create_calendar_event(
                        title=f"[Zoom] {topic or 'Meeting'}",
                        start_time=start.isoformat(),
                        end_time=end.isoformat(),
                        description=f"Zoom Meeting Link: {join_url}\nPassword: {password}",
                        add_meet_link=False # We already have Zoom
                    )
                    if cal_res and cal_res.get("link"):
                        reply += f"\n\n📅 تم إضافة الموعد للتقويم بنجاح وسيتم تنبيهك قبل البدء."
                except Exception as cal_err:
                    logger.warning(
                        "Failed to sync Zoom to Calendar (%s)",
                        type(cal_err).__name__,
                    )
                
                _emit(DONE, "Completed.")
                return {
                    "chat_reply": reply,
                    "meeting_link": join_url,
                    "calendar_link": cal_res.get("link") if 'cal_res' in locals() else None,
                    "current_step": "meeting_creation",
                    "active_agents": ["Meeting Agent", "Zoom API", "Google Calendar"]
                }

            # Google Meet logic
            _emit(RUNNING, f"Scheduling {topic or 'Meeting'} on Google Calendar...")
            from agents.tools.google.calendar_tool import create_calendar_event
            result = await create_calendar_event(
                title=topic or "اجتماع",
                start_time=start.isoformat(),
                end_time=end.isoformat(),
                add_meet_link=True
            )
            
            if result and result.get("link"):
                reply = (
                    f"✅ **تم إنشاء الاجتماع بنجاح!**\n\n"
                    f"📋 **العنوان:** {topic}\n"
                    f"📅 **التاريخ:** {meeting_date.strftime('%Y-%m-%d')}\n"
                    f"⏰ **الوقت:** {start.strftime('%I:%M %p')}\n"
                    f"🔗 **رابط الاجتماع:** {result['link']}\n"
                )
            else:
                reply = f"✅ تم إنشاء الحدث في التقويم.\n📅 {meeting_date} الساعة {start.strftime('%I:%M %p')}"
                
            _emit(DONE, "Completed.")
            return {
                "current_step": "meeting",
                "chat_reply": reply,
                "active_agents": ["Meeting Agent"]
            }
            
        except (ImportError, RuntimeError, Exception) as e:
            # Fallback to Computer Use
            logger.warning(
                "%s step failed (%s); falling back to the browser",
                step_label,
                type(e).__name__,
            )
            _emit(RUNNING, f"{step_label} failed. Falling back to browser...")
            from agents.computer_use_agent.agent import run_agent as computer_run
            
            if is_zoom:
                computer_prompt = (
                    f"Go to zoom.us/meeting/schedule or start a quick meeting. "
                    f"The user wants a Zoom meeting titled: '{topic}'. Retrieve the link."
                )
            else:
                computer_prompt = (
                    f"Open meet.google.com, click 'New meeting', copy the link. Title: '{topic}'"
                )

            computer_state = { **state, "user_input": computer_prompt }
            res_comp = await computer_run(computer_state)
            return {
                "chat_reply": res_comp.get("chat_reply", "عذراً، فشلت كل المحاولات لإنشاء الاجتماع."),
                "active_agents": ["Meeting Agent", "Computer Use Agent"]
            }
    except Exception as e:
        logger.error("Creating the meeting failed (%s)", type(e).__name__)
        return {
            "current_step": "meeting",
            "chat_reply": "عذراً، حدث خطأ أثناء إنشاء الاجتماع. حاول مرة أخرى.",
            "active_agents": ["Meeting Agent"]
        }


def _parse_time_from_text(text: str, now: datetime.datetime) -> tuple:
    """Extract hour and minute from Arabic/English text. Returns (hour, minute)."""
    
    arabic_nums = {'٠':'0','١':'1','٢':'2','٣':'3','٤':'4','٥':'5','٦':'6','٧':'7','٨':'8','٩':'9'}
    normalized = text
    for ar, en in arabic_nums.items():
        normalized = normalized.replace(ar, en)
    
    # Try patterns like "الساعه 7" or "at 7" or "7:30"
    time_patterns = [
        r'الساع[هة]\s*(\d{1,2})(?::(\d{2}))?',
        r'at\s+(\d{1,2})(?::(\d{2}))?',
        r'(\d{1,2}):(\d{2})',
    ]
    
    for pattern in time_patterns:
        m = re.search(pattern, normalized)
        if m:
            hour = int(m.group(1))
            minute = int(m.group(2)) if m.group(2) else 0
            
            # PM detection
            # Latin markers match whole words only: a bare "am" would match
            # inside "team"/"name" and silently flip the hour.
            low = text.lower()
            is_pm = "مساء" in text or re.search(r"\b(pm|evening|night)\b", low)
            is_am = "صباح" in text or re.search(r"\b(am|morning)\b", low)
            if is_pm:
                if hour < 12:
                    hour += 12
            elif is_am:
                if hour == 12:
                    hour = 0
            else:
                # Default: if hour <= 6, assume PM
                if hour <= 6:
                    hour += 12
            
            return (hour, minute)
    
    # Fallback: 1 hour from now
    future = now + datetime.timedelta(hours=1)
    return (future.hour, 0)
