import re as _re
from dataclasses import dataclass
from typing import Optional


@dataclass
class RouteDecision:
    block: str
    intent_detail: str
    confidence: float
    skip_llm: bool
    reason: str


# ── Fast-match pattern sets (no LLM needed) ──────────────────────────────────

_GREETING_WORDS = frozenset({
    "hi", "hello", "hey", "yo", "sup",
    "مرحبا", "اهلا", "سلام", "صباح", "مساء", "هاي", "اهلاً", "مرحبه",
})

_THANKS_WORDS = frozenset({
    "thanks", "thank you", "thx", "ty",
    "شكرا", "شكراً", "مشكور", "تسلم", "الله يعطيك العافيه",
})

_CONFIRM_WORDS = frozenset({
    "ok", "okay", "yes", "yep", "sure", "got it", "alright",
    "اه", "اوك", "تمام", "نعم", "حاضر", "ماشي", "طيب", "اكيد",
})

_GITHUB_KEYWORDS = frozenset({
    "github", "git", "repo", "repos", "repository", "pr", "pull request",
    "issue", "issues", "commit", "branch", "gist",
    "جت هب", "جيت هب", "ريبو", "ريبوز", "مشاريعي", "مشاريع",
})

_EMAIL_KEYWORDS = frozenset({
    "email", "inbox", "mail", "unread",
    "ايميل", "بريد", "رسائل", "رساله", "الوارد",
})

_SPOTIFY_KEYWORDS = frozenset({
    "spotify", "play", "pause", "music", "song", "playlist",
    "سبوتيفاي", "شغل", "اغنيه", "اغاني", "موسيقى",
})

_WALLET_KEYWORDS = frozenset({
    "wallet", "crypto", "bitcoin", "btc", "eth", "balance",
    "محفظه", "محفظة", "كريبتو", "بيتكوين", "رصيد",
})

_BUILD_PATTERNS = _re.compile(
    r"\b(build|create|construct|make me|set up|ابني|اعمل|انشئ|صمم|سوي)\b",
    _re.IGNORECASE | _re.UNICODE,
)

_CODE_RUN_PATTERNS = _re.compile(
    r"\b(run this|execute|نفذ|شغل الكود|شغل كود)\b",
    _re.IGNORECASE | _re.UNICODE,
)

_BRIEFING_KEYWORDS = frozenset({
    "daily briefing", "daily update", "briefing",
    "ملخص يومي", "تحديث يومي", "بريفنج",
})


def _normalize_ar(text: str) -> str:
    """Minimal Arabic normalization for matching."""
    text = _re.sub(r'[إأآا]', 'ا', text)
    text = text.replace('ة', 'ه')
    text = text.replace('ى', 'ي')
    text = _re.sub(r'[\u064B-\u065F\u0670]', '', text)
    return text


def _tokens(text: str) -> set:
    """Split text into lowercase normalized word tokens."""
    raw = text.lower().strip()
    norm = _normalize_ar(raw)
    words = set(norm.split())
    # Also add bigrams for multi-word keywords
    parts = norm.split()
    for i in range(len(parts) - 1):
        words.add(f"{parts[i]} {parts[i+1]}")
    return words


def apply_rules(inp, state: dict) -> Optional[RouteDecision]:
    # ── Rule 0: Empty input ──
    if not inp.user_input.strip() or inp.word_count < 1:
        return RouteDecision("chat", "null", 1.0, True, "empty_input")

    # ── Rule 1: Active file session continuation ──
    if state.get("active_file_session") and state.get("file_session_step") != "done":
        return RouteDecision(
            "file_intelligence",
            state.get("file_session_step", "menu"),
            1.0, True, "session_continuation",
        )

    # ── Rule 2: Files with minimal text ──
    if inp.has_files and inp.word_count < 4:
        return RouteDecision("file_intelligence", "menu", 1.0, True, "file_no_text")

    text_lower = inp.user_input.lower().strip()
    words = _tokens(inp.user_input)

    # ── Rule 3: Greetings (< 15 chars) ──
    if inp.word_count <= 4 and words & _GREETING_WORDS:
        return RouteDecision("chat", "greeting", 1.0, True, "greeting_detected")

    # ── Rule 4: Thanks / Confirmations ──
    if inp.word_count <= 5 and (words & _THANKS_WORDS or words & _CONFIRM_WORDS):
        return RouteDecision("chat", "qa", 0.95, True, "thanks_or_confirm")

    # ── Rule 5: GitHub keywords ──
    if words & _GITHUB_KEYWORDS:
        return RouteDecision("github", "null", 0.95, True, "github_keyword")

    # ── Rule 6: Email keywords ──
    if words & _EMAIL_KEYWORDS:
        return RouteDecision("email", "null", 0.95, True, "email_keyword")

    # ── Rule 7: Spotify keywords ──
    if words & _SPOTIFY_KEYWORDS:
        return RouteDecision("spotify", "null", 0.95, True, "spotify_keyword")

    # ── Rule 8: Wallet keywords ──
    if words & _WALLET_KEYWORDS:
        return RouteDecision("wallet", "null", 0.95, True, "wallet_keyword")

    # ── Rule 9: Daily briefing ──
    if words & _BRIEFING_KEYWORDS:
        return RouteDecision("daily_briefing", "null", 0.95, True, "briefing_keyword")

    # ── Rule 10: Build / create project → computer_use ──
    if _BUILD_PATTERNS.search(inp.user_input) and inp.word_count >= 3:
        return RouteDecision("computer_use", "null", 0.90, True, "build_keyword")

    # ── Rule 11: Run code snippet → code_execution ──
    if _CODE_RUN_PATTERNS.search(inp.user_input) and inp.word_count < 20:
        return RouteDecision("code_execution", "null", 0.90, True, "code_run_keyword")

    # No rule matched → LLM router will decide
    return None
