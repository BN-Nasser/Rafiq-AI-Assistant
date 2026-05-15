import os
import base64
import mimetypes
from pathlib import Path
from typing import Optional

from graph.state import GraphState
from agents.file_agent.core import FileCore
from graph.agent_types.base import FILE_INTEL

_IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}


def _try_vision_image_analysis(file_path: str, user_input: str) -> Optional[str]:
    """If the chat model supports vision, return a short analysis of the image."""
    ext = Path(file_path).suffix.lower()
    if ext not in _IMAGE_EXT:
        return None
    try:
        from langchain_core.messages import HumanMessage
        from utils.model_router import get_model_router
    except Exception:
        return None
    try:
        mime, _ = mimetypes.guess_type(file_path)
        mime = mime or "image/jpeg"
        data = Path(file_path).read_bytes()
        b64 = base64.standard_b64encode(data).decode("ascii")
        url = f"data:{mime};base64,{b64}"
        prompt = (user_input or "").strip() or "Describe what you see in this image clearly."
        llm = get_model_router().get_llm_for_task("chat")
        msg = HumanMessage(
            content=[
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": url}},
            ]
        )
        r = llm.invoke([msg])
        text = getattr(r, "content", r)
        if isinstance(text, list):
            parts = []
            for item in text:
                if isinstance(item, dict):
                    parts.append(item.get("text") or item.get("content") or str(item))
                else:
                    parts.append(str(item))
            text = "\n".join(parts)
        return str(text).strip() or None
    except Exception:
        return None


async def run(state: GraphState) -> dict:
    """File Intelligence Agent Node."""
    import time
    import asyncio
    from graph.agent_types.base import build_agent_event, RUNNING, DONE, ERROR, FILE_INTEL
    
    start_time = time.time()
    def emit(status, action, error=None):
        elapsed = time.time() - start_time
        event = build_agent_event(FILE_INTEL, status, action, elapsed, error)
        if not state.get("pipeline_log"): state["pipeline_log"] = []
        state["pipeline_log"].append(event)
        state["current_node"] = FILE_INTEL
        state["current_action"] = action

    try:
        emit(RUNNING, "Initializing file intelligence...")
        files = state.get("files", []) or state.get("uploaded_files", [])
        intent_detail = state.get("intent_detail", "menu")
        
        if not files:
            emit(RUNNING, "No files found to analyze.")
            emit(DONE, "Completed.")
            return {
                "current_step": "file_analysis", 
                "chat_reply": "لم أتمكن من العثور على أي ملفات لتحليلها. يرجى رفع ملف أولاً."
            }
            
        file_path = files[0] if isinstance(files, list) else files

        if not isinstance(file_path, str):
            emit(RUNNING, "Unsupported file reference.")
            emit(DONE, "Completed.")
            return {
                "current_step": "file_analysis",
                "chat_reply": "عذراً، لم أتمكن من قراءة الملف المرفق. يرجى محاولة رفعه مرة أخرى عبر لوحة التحكم.",
            }

        # Run vision analysis in thread to avoid blocking
        vision_reply = await asyncio.to_thread(_try_vision_image_analysis, file_path, state.get("user_input", ""))
        if vision_reply:
            emit(RUNNING, "Image analysis complete.")
            emit(DONE, "Completed.")
            return {
                "file_kind": "image",
                "file_meta": {"path": file_path, "kind": "image"},
                "analysis_result": {"eda": None, "pdf": None},
                "ui_component": "default",
                "chat_reply": vision_reply,
                "current_step": "file_analysis",
            }

        emit(RUNNING, f"Analyzing file: {os.path.basename(file_path)}...")
        core = FileCore()
        
        # Move CPU-bound analysis to thread pool
        res = await asyncio.to_thread(core.analyze_file, file_path, intent_detail)
        
        emit(RUNNING, "Extracting metadata and insights...")
        reply = "تم استلام الملف وجاري تحليله بنجاح."
        if res.error:
            reply = f"حدث خطأ أثناء التحليل: {res.error}"
            
        emit(DONE, "Completed.")
        return {
            "file_kind": res.meta.kind if res.meta else "none",
            "file_meta": res.meta.__dict__ if res.meta else {},
            "analysis_result": {
                "eda": res.eda.__dict__ if res.eda else None, 
                "pdf": res.pdf.__dict__ if res.pdf else None
            },
            "ui_component": res.ui_component,
            "chat_reply": reply,
            "current_step": "file_analysis"
        }
    except Exception as e:
        from utils.llm import log
        log("FileAgent", f"Crash protected: {str(e)}", "ERROR")
        emit(ERROR, f"Error: {str(e)}", error=str(e))
        return {
            "current_step": "file_analysis",
            "chat_reply": "عذراً، حدث خطأ تقني أثناء تحليل الملف. يرجى المحاولة مرة أخرى أو استخدام تنسيق ملف مختلف.",
            "active_agents": ["File Agent"]
        }
