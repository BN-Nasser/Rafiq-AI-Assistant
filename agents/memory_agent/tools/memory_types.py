from dataclasses import dataclass, field
from typing import Dict, List


@dataclass
class MemoryContext:
    facts: List[str]
    preferences: Dict[str, str]
    recent_events: List[str]
    conversation_buffer: List[str] = field(default_factory=list)
    context_summary: str = ""


MODEL_CONTEXT_LIMITS = {
    "gemini-2.5-flash-lite": 1_000_000,
    "gemini-3.1-flash-lite": 1_000_000,
    "gemini-2.0-flash-lite": 1_000_000,
    "gemini-2.0-flash": 1_000_000,
    "llama-3.3-70b-versatile": 128_000,
    "llama-3.1-8b-instant": 128_000,
    "qwen3:4b": 8_192,
    "qwen3:1.7b": 4_096,
    "qwen2.5:3b-instruct-q5_K_M": 8_192,
    "qwen2.5:3b-instruct": 8_192,
    "qwen2.5:1.5b-instruct": 4_096,
    "qwen2.5-coder:3b": 8_192,
    "qwen2.5-coder:1.5b": 4_096,
    "gemma4:e2b-it-q4_K_M": 4_096,
    "gemma4:e2b-it": 4_096,
    "granite4:latest": 4_096,
    "phi3:3.8b": 8_192,
    "phi3:mini": 8_192,
    "default": 4_096,
}