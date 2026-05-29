"""
utils/compactor.py — Conversation Compaction Engine
Inspired by OpenClaw's compaction.ts.
Automatically summarizes old conversation turns to save tokens.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Conservative defaults for Rafiq's context budget
MAX_BUFFER_TOKENS = 2000       # Trigger compaction above this
SUMMARY_TARGET_TOKENS = 400    # Target size for compacted summary
KEEP_RECENT_TURNS = 4          # Always keep the last N turns verbatim
CHARS_PER_TOKEN = 4            # Rough estimate for Arabic/English mix


def estimate_tokens(text: str) -> int:
    """Rough token estimate — works for Arabic + English mix."""
    return max(1, len(text) // CHARS_PER_TOKEN)


def estimate_buffer_tokens(buffer: list[str]) -> int:
    """Estimate total tokens in a conversation buffer."""
    return sum(estimate_tokens(turn) for turn in buffer)


class ConversationCompactor:
    """
    Monitors conversation buffer size and compacts old turns into summaries.

    Strategy:
    1. Keep the last KEEP_RECENT_TURNS verbatim (they're most relevant).
    2. If total tokens > MAX_BUFFER_TOKENS, summarize the older turns.
    3. Replace old turns with a single "[Summary]" entry.

    This mimics OpenClaw's approach where context is split into:
    - Stable prefix (system prompt) — cached
    - Compacted history (summarized) — minimal tokens
    - Recent turns (verbatim) — full context
    """

    def __init__(self, max_tokens: int = MAX_BUFFER_TOKENS,
                 summary_target: int = SUMMARY_TARGET_TOKENS,
                 keep_recent: int = KEEP_RECENT_TURNS):
        self.max_tokens = max_tokens
        self.summary_target = summary_target
        self.keep_recent = keep_recent
        self._last_summary: Optional[str] = None

    def needs_compaction(self, buffer: list[str]) -> bool:
        """Check if the buffer exceeds the token budget."""
        return estimate_buffer_tokens(buffer) > self.max_tokens

    async def compact(self, buffer: list[str], summarize_fn=None) -> list[str]:
        """
        Compact the buffer if it exceeds the token budget.

        Args:
            buffer: List of conversation turns ("User: ...", "Rafiq: ...")
            summarize_fn: Async callable(text) -> summary. If None, uses extractive fallback.

        Returns:
            Compacted buffer with summary + recent turns.
        """
        if not self.needs_compaction(buffer):
            return buffer

        # Split: old turns (to summarize) + recent turns (to keep)
        old_turns = buffer[:-self.keep_recent] if len(buffer) > self.keep_recent else []
        recent_turns = buffer[-self.keep_recent:] if len(buffer) > self.keep_recent else buffer

        if not old_turns:
            return buffer

        old_text = "\n".join(old_turns)
        old_tokens = estimate_tokens(old_text)

        logger.info(f"[Compactor] Compacting {len(old_turns)} old turns "
                     f"({old_tokens} tokens) → target {self.summary_target} tokens")

        # Summarize
        if summarize_fn:
            try:
                summary = await summarize_fn(old_text)
            except Exception as e:
                logger.warning(f"[Compactor] LLM summary failed: {e}. Using extractive fallback.")
                summary = self._extractive_summary(old_turns)
        else:
            summary = self._extractive_summary(old_turns)

        self._last_summary = summary
        summary_tokens = estimate_tokens(summary)
        saved = old_tokens - summary_tokens
        logger.info(f"[Compactor] Saved {saved} tokens "
                     f"({old_tokens} → {summary_tokens}). "
                     f"Buffer: {len(old_turns)+len(recent_turns)} → {1+len(recent_turns)} turns")

        return [f"[Conversation Summary]\n{summary}"] + recent_turns

    def _extractive_summary(self, turns: list[str]) -> str:
        """
        Fallback: Extract key facts from turns without LLM.
        Keeps first sentence of each Rafiq response + all User questions.
        """
        parts = []
        for turn in turns:
            if turn.startswith("User:"):
                # Keep user messages short
                msg = turn[5:].strip()
                if len(msg) > 100:
                    msg = msg[:100] + "..."
                parts.append(f"User asked: {msg}")
            elif turn.startswith("Rafiq:"):
                # Keep first sentence only
                msg = turn[6:].strip()
                first_sentence = msg.split(".")[0].split("،")[0]
                if first_sentence:
                    parts.append(f"Rafiq answered about: {first_sentence}")

        # Truncate if still too long
        result = "\n".join(parts)
        max_chars = self.summary_target * CHARS_PER_TOKEN
        if len(result) > max_chars:
            result = result[:max_chars] + "..."

        return result

    @property
    def last_summary(self) -> Optional[str]:
        """Return the last generated summary for debugging."""
        return self._last_summary


# ── Singleton for use across the pipeline ──
_compactor: Optional[ConversationCompactor] = None


def get_compactor() -> ConversationCompactor:
    """Get or create the singleton compactor."""
    global _compactor
    if _compactor is None:
        _compactor = ConversationCompactor()
    return _compactor
