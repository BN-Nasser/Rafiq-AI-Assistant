import os
import base64
import mimetypes
from pathlib import Path
from typing import Optional

from graph.state import GraphState
from agents.file_agent.core import FileCore
from graph.sse_protocol import AgentEventEmitter, FILE_INTEL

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


def run(state: GraphState) -> dict:
    """File Intelligence Agent Node."""
    with AgentEventEmitter(FILE_INTEL, state, "Initializing file intelligence...") as emitter:
        files = state.get("files", []) or state.get("uploaded_files", [])
        intent_detail = state.get("intent_detail", "menu")
        
        if not files:
            emitter.update("No files found to analyze.")
            return {
                "current_step": "file_analysis", 
                "chat_reply": "I couldn't find any files to analyze. Please upload a file first."
            }
            
        file_path = files[0] if isinstance(files, list) else files

        if not isinstance(file_path, str):
            emitter.update("Unsupported file reference (expected a path).")
            return {
                "current_step": "file_analysis",
                "chat_reply": "لم أتمكن من قراءة المرفق. جرّب إعادة إرسال الصورة أو رفع الملف من الواجهة.",
            }

        vision_reply = _try_vision_image_analysis(file_path, state.get("user_input", ""))
        if vision_reply:
            emitter.update("Image analysis complete.")
            return {
                "file_kind": "image",
                "file_meta": {"path": file_path, "kind": "image"},
                "analysis_result": {"eda": None, "pdf": None},
                "ui_component": "default",
                "chat_reply": vision_reply,
                "current_step": "file_analysis",
            }

        emitter.update(f"Analyzing file: {os.path.basename(file_path)}...")
        core = FileCore()
        res = core.analyze_file(file_path, intent_detail)
        
        emitter.update("Extracting metadata and insights...")
        reply = "The file has been received and is being analyzed."
        if res.error:
            reply = f"An error occurred during analysis: {res.error}"
            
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
