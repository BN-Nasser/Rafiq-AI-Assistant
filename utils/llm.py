import json
import urllib.request
from config.config import get_active_profile
from utils.model_router import get_model_router

def release_model():
    """Releases the Ollama model from VRAM."""
    profile = get_active_profile()
    if profile.get("client_type") != "local": return
    model_name = profile.get("model_name")
    
    try:
        req = urllib.request.Request(
            "http://localhost:11434/api/generate", 
            data=json.dumps({"model": model_name, "keep_alive": 0}).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )
        urllib.request.urlopen(req, timeout=5)
    except Exception as e:
        log("VRAM_Manager", f"Failed to release {model_name}: {e}", level="WARNING")

import sys

def _normalize_llm_content(content):
    """Normalize model response content into plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                # Explicitly check for keys to avoid falsy empty string fallback
                if "text" in item: parts.append(str(item["text"]))
                elif "content" in item: parts.append(str(item["content"]))
                else: parts.append(str(item))
            else:
                parts.append(str(item))
        return "".join(parts)
    if isinstance(content, dict):
        if "text" in content: return str(content["text"])
        if "content" in content: return str(content["content"])
        return str(content)
    return str(content)

def chat(prompt, system="", agent_name="Rafiq", stream_to_console=False, **kwargs):
    try:
        from utils.model_router import get_model_router
        llm = get_model_router().get_llm_for_task("chat")
        
        # Qwen3 reasoning optimization: append /no_think to disable slow thinking tokens
        # This is safe — non-Qwen models simply ignore this tag
        if system and "/no_think" not in system:
            system = system.rstrip() + " /no_think"
        elif not system:
            system = "/no_think"
        
        messages = [
            ("system", system),
            ("user", prompt),
        ]
        
        if stream_to_console:
            print(f"\n\033[92m[{agent_name}]\033[0m ", end="", flush=True)
            full_response = ""
            for chunk in llm.stream(messages, **kwargs):
                piece = _normalize_llm_content(getattr(chunk, "content", chunk))
                print(piece, end="", flush=True)
                full_response += piece
            print("\n")
            return full_response
        else:
            response = llm.invoke(messages, **kwargs)
            return _normalize_llm_content(getattr(response, "content", response))
    except Exception as exc:
        log(agent_name, f"Error in chat: {exc}", level="ERROR")
        raise

def chat_with_messages(messages, agent_name="Rafiq", stream_to_console=True, **kwargs):
    try:
        llm = get_model_router().get_llm_for_task("chat")
        
        # Enable Qwen reasoning tokens disable helper
        # If the first system message exists, append /no_think
        if messages and len(messages) > 0 and messages[0][0] == "system":
            sys_msg = messages[0][1]
            if "/no_think" not in sys_msg:
                messages[0] = ("system", sys_msg.rstrip() + " /no_think")
        
        if stream_to_console:
            print(f"\n\033[96m[{agent_name}]\033[0m ", end="", flush=True)
            full_response = ""
            for chunk in llm.stream(messages, **kwargs):
                piece = _normalize_llm_content(getattr(chunk, "content", chunk))
                print(piece, end="", flush=True)
                full_response += piece
            print("\n")
            return full_response
        else:
            response = llm.invoke(messages, **kwargs)
            return _normalize_llm_content(getattr(response, "content", response))
    except Exception as exc:
        log(agent_name, f"Error in chat_with_messages: {exc}", level="ERROR")
        raise

from utils.logger import log
