from dataclasses import dataclass
from typing import List, Optional
import re

@dataclass
class StandardInput:
    user_input: str
    file_paths: List[str]
    file_kinds: List[str]
    has_files: bool
    channel: str                # "web"|"whatsapp"|"telegram"|"api"
    sender_id: str
    message_lang: str           # "ar"|"en"|"mixed"
    is_continuation: bool       # based on active_file_session
    word_count: int
    has_question_mark: bool
    detected_keywords: List[str]

def detect_language(text: str) -> str:
    if not text: return "en"
    arabic_chars = sum(1 for c in text if '\u0600' <= c <= '\u06FF')
    english_chars = sum(1 for c in text if '\u0041' <= c <= '\u005A' or '\u0061' <= c <= '\u007A')
    
    total = arabic_chars + english_chars
    if total == 0: return "en"
    
    ratio = arabic_chars / total
    if ratio > 0.6: return "ar"
    if ratio < 0.2: return "en"
    return "mixed"

def normalize_input(raw_input: dict, state: dict) -> StandardInput:
    user_input = raw_input.get("message", raw_input.get("user_input", ""))
    
    # Channel detection
    channel = raw_input.get("channel")
    if not channel:
        channel = "api"
        if "entry" in raw_input and "changes" in raw_input:
            channel = "whatsapp"
        elif "update_id" in raw_input and "message" in raw_input:
            channel = "telegram"
        elif raw_input.get("ui_source") == "web":
            channel = "web"
    
    sender_id = str(raw_input.get("sender_id", raw_input.get("user_id", "unknown")))
    
    file_paths = raw_input.get("file_paths")
    if not file_paths:
        file_paths = raw_input.get("uploaded_files", [])
    if file_paths is None:
        file_paths = []

    file_kinds: List[str] = []
    for f in file_paths:
        if isinstance(f, str):
            file_kinds.append(f.split(".")[-1].lower() if "." in f else "unknown")
        elif isinstance(f, dict):
            file_kinds.append(str(f.get("type", "unknown")).lower())
        else:
            file_kinds.append("unknown")
    
    word_count = len(user_input.split())
    has_question_mark = "?" in user_input or "؟" in user_input
    
    return StandardInput(
        user_input=user_input,
        file_paths=file_paths,
        file_kinds=file_kinds,
        has_files=len(file_paths) > 0 or bool(raw_input.get("has_files")),
        channel=channel,
        sender_id=sender_id,
        message_lang=detect_language(user_input),
        is_continuation=state.get("active_file_session", False),
        word_count=word_count,
        has_question_mark=has_question_mark,
        detected_keywords=[] # Filled by rules if needed
    )
