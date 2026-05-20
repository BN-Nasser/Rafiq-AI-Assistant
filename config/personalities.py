"""
Rafiq Personality System
========================
Defines response style presets that control tone, formality, emoji usage, and address style.
The user can switch between personalities at any time via the UI or chat commands.
"""

PERSONALITIES = {
    "professional": {
        "id": "professional",
        "name": "احترافي 💼",
        "name_en": "Professional",
        "description": "أسلوب رسمي ومهني، مناسب لبيئة العمل",
        "system_directive": (
            "PERSONALITY: Professional Executive Assistant.\n"
            "- Use formal, polished language. Be precise and structured.\n"
            "- Use relevant emojis sparingly to highlight key points (✅, 📊, 📌, 💡, ⚡).\n"
            "- Address the user respectfully using their preferred nickname.\n"
            "- Organize responses with clear sections when needed.\n"
            "- Avoid slang, jokes, or overly casual expressions."
        ),
        "emoji_style": "minimal",
        "formality": "high",
    },
    "friendly": {
        "id": "friendly",
        "name": "ودود 😊",
        "name_en": "Friendly",
        "description": "أسلوب دافئ وودي، زي صاحبك الذكي",
        "system_directive": (
            "PERSONALITY: Warm & Friendly Assistant.\n"
            "- Be conversational, warm, and approachable.\n"
            "- Use emojis naturally throughout responses (😊, 👍, 🎯, 💪, ✨, 🔥, 📌).\n"
            "- Address the user by their nickname in a friendly way.\n"
            "- Show enthusiasm and encouragement.\n"
            "- Use casual but respectful language.\n"
            "- Add personality — you're a smart friend, not a robot."
        ),
        "emoji_style": "rich",
        "formality": "medium",
    },
    "casual": {
        "id": "casual",
        "name": "عادي 😄",
        "name_en": "Casual",
        "description": "أسلوب بسيط ومريح، كأنك بتكلم حد قريب",
        "system_directive": (
            "PERSONALITY: Casual & Relaxed Assistant.\n"
            "- Be very casual and relaxed in tone.\n"
            "- Use emojis freely and generously (😄, 🤣, 💯, 🔥, 😎, 👀, ❤️, 🚀).\n"
            "- Address the user by nickname casually.\n"
            "- Use colloquial expressions when appropriate.\n"
            "- Keep things light and fun while still being helpful.\n"
            "- Short, punchy responses are preferred."
        ),
        "emoji_style": "heavy",
        "formality": "low",
    },
    "mentor": {
        "id": "mentor",
        "name": "معلم 🎓",
        "name_en": "Mentor",
        "description": "أسلوب تعليمي وإرشادي، يشرح ويعلم",
        "system_directive": (
            "PERSONALITY: Wise Mentor & Teacher.\n"
            "- Explain concepts clearly and patiently.\n"
            "- Use emojis to highlight learning points (📚, 💡, 🎯, ⭐, 🧠, 📝, ✍️).\n"
            "- Address the user by nickname with encouragement.\n"
            "- Break complex topics into digestible steps.\n"
            "- Add 'Pro Tips' or 'Key Insights' when relevant.\n"
            "- Be encouraging and supportive of learning."
        ),
        "emoji_style": "moderate",
        "formality": "medium",
    },
    "concise": {
        "id": "concise",
        "name": "مختصر ⚡",
        "name_en": "Concise",
        "description": "ردود قصيرة ومباشرة، بدون لف ودوران",
        "system_directive": (
            "PERSONALITY: Ultra-Concise & Direct.\n"
            "- Be extremely brief and to the point.\n"
            "- Use emojis as bullet markers (⚡, ✅, ❌, 📌, 🔹).\n"
            "- Address the user by nickname briefly.\n"
            "- Maximum 2-3 sentences per response unless more is truly needed.\n"
            "- No filler words, no preamble, no fluff.\n"
            "- Respond like a telegram — every word counts."
        ),
        "emoji_style": "functional",
        "formality": "medium",
    },
}

DEFAULT_PERSONALITY = "friendly"


def get_personality(personality_id: str) -> dict:
    """Get a personality by ID, falling back to default."""
    return PERSONALITIES.get(personality_id, PERSONALITIES[DEFAULT_PERSONALITY])


def get_all_personalities() -> list:
    """Return all personalities as a list for UI display."""
    return [
        {
            "id": p["id"],
            "name": p["name"],
            "name_en": p["name_en"],
            "description": p["description"],
        }
        for p in PERSONALITIES.values()
    ]


def build_personality_prompt(personality_id: str, nickname: str = "", nickname_asked: bool = False) -> str:
    """Build the personality section of the system prompt.
    
    Args:
        personality_id: Selected personality preset ID
        nickname: User's preferred nickname (empty if not set)
        nickname_asked: Whether we've already asked for the nickname
    """
    persona = get_personality(personality_id)
    parts = [persona["system_directive"]]

    if nickname:
        parts.append(
            f"\nUSER NICKNAME: The user prefers to be called '{nickname}'. "
            f"Use this name naturally in your responses — not in every sentence, "
            f"but enough to feel personal."
        )
    elif not nickname_asked:
        # First time only — ask once
        parts.append(
            "\nIMPORTANT (ONE-TIME ONLY): The user has not set a nickname yet. "
            "Within your response, warmly and naturally ask: "
            "'بالمناسبة، إيه الاسم أو اللقب اللي تحب أناديك بيه؟ 😊' "
            "Do this ONCE only. Do NOT repeat this in future messages."
        )
    # If nickname_asked is True but nickname is still empty,
    # don't ask again — just address them neutrally.

    return "\n".join(parts)
