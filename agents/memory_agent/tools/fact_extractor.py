import logging
import json
import re
from utils.llm import chat

class FactExtractor:
    """
    Extracts meaningful facts from conversations.
    Filters out noise aggressively.
    Updates UserProfile automatically for critical facts.
    """

    MIN_FACT_LENGTH = 15      # chars
    MAX_FACTS_PER_TURN = 3    # don't over-extract

    NOISE_PHRASES = [
        "تمام", "اوكي", "ok", "okay", "شكرا", "thanks",
        "ماشي", "يلا", "هيا", "حسنا", "طيب", "عظيم",
        "ممتاز", "رائع", "جميل", "كويس", "good", "great",
        "yes", "no", "نعم", "لا", "أيوه", "لأ"
    ]

    def is_noise(self, text: str) -> bool:
        """True if text is too short or a filler phrase."""
        text_clean = text.strip().lower()
        if len(text_clean) < self.MIN_FACT_LENGTH:
            return True
        if text_clean in [n.lower() for n in self.NOISE_PHRASES]:
            return True
        # Too many repeated characters (like "...")
        if len(set(text_clean)) < 4:
            return True
        return False

    def extract(self, user_text: str, rafiq_text: str) -> list[dict]:
        """
        Extract facts from a conversation turn.
        Returns list of dicts:
        [{"text": str, "importance": int, "category": str}]
        """
        facts = []
        combined = f"{user_text}\n{rafiq_text}"

        if self.is_noise(user_text):
            return []

        # Use LLM to extract facts
        prompt = f"""
        Analyze this conversation and extract important facts
        about the user. Ignore greetings and filler phrases.
        Focus on facts about identity, preferences, projects.

        User message: {user_text[:500]}
        Assistant reply: {rafiq_text[:300]}

        Return a JSON array only. No other text.
        Format:
        [
          {{
            "fact": "fact description in English",
            "category": "personal|preference|project|contact|health",
            "importance": 1
          }}
        ]

        Importance scale:
        5 = name, age, job, health condition, location
        4 = strong preferences, recurring habits, key contacts
        3 = general interests, tools used, topics followed
        1-2 = skip these

        Rules:
        - Use English ONLY for the fact description, regardless of the input language.
        - Maximum 3 facts per turn
        - Only include importance >= 3
        - Return [] if no important facts found
        - Return JSON array only, nothing else
        """
        try:
            response = chat(
                prompt,
                system="You are a fact extractor. Return JSON only.",
                agent_name="FactExtractor",
                max_tokens=300
            )
            response = response.strip()
            match = re.search(r'\[.*?\]', response, re.DOTALL)
            if match:
                extracted = json.loads(match.group())
                for item in extracted:
                    if (isinstance(item, dict)
                            and item.get("fact")
                            and item.get("importance", 0) >= 3
                            and not self.is_noise(item["fact"])):
                        facts.append(item)
                        # Update UserProfile for critical
                        if item.get("importance", 0) >= 4:
                            from agents.memory_agent.tools.user_profile import UserProfile
                            UserProfile().extract_and_update(item["fact"])
        except Exception as e:
            logging.getLogger(__name__).warning(f"FactExtractor failed: {e}")

        return facts[:self.MAX_FACTS_PER_TURN]
