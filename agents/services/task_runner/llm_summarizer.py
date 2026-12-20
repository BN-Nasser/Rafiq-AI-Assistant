import os
import logging
from typing import Optional

from utils.llm import chat

logger = logging.getLogger(__name__)


def summarize_with_llm(text: str, prompt_prefix: Optional[str] = None, max_tokens: int = 1024) -> str:
    """Use the system LLM to generate a professional summary for the given text.
    Falls back to a short heuristic if the LLM call fails.
    """
    if not text or not text.strip():
        return ""

    system = (
        (prompt_prefix or "You are an expert summarizer. Produce a concise professional summary in Arabic or English depending on the input language, include key points and action items.")
    )
    try:
        # Keep prompt concise; provide the text as user content
        response = chat(text, system=system, agent_name="AttachmentSummarizer", stream_to_console=False)
        if response and isinstance(response, str) and response.strip():
            return response.strip()
    except Exception as e:
        # The exception text and traceback can carry the document being
        # summarized; only the category is logged.
        logger.error("LLM summarization failed (error category: %s)", type(e).__name__)

    # Fallback: simple heuristic
    short = text.strip()[:800]
    return short + ("..." if len(text) > 800 else "")
