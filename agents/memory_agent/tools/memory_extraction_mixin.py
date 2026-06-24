import json
import logging
import re
from datetime import datetime, timedelta

from agents.memory_agent.tools.collections import COLLECTIONS

logger = logging.getLogger(__name__)


class MemoryExtractionMixin:
    _SKIP_PATTERNS = {
        "مرحبا", "اهلا", "شكرا", "تمام", "اوك", "ok", "hi", "hello",
        "thanks", "thank you", "bye", "سلام", "صباح الخير", "مساء الخير",
        "نعم", "لا", "yes", "no", "ماشي", "حاضر", "طيب",
    }

    def extract_and_store(self, conversation: str, llm):
        if self._is_trivial_conversation(conversation):
            logger.debug("Skipping extraction for trivial conversation.")
            return

        prompt = f"""/no_think
Extract info from this conversation as JSON ONLY:
{{"facts":[{{"key":"...","value":"...","category":"personal|professional|location|contact"}}],"preferences":[{{"key":"...","value":"..."}}],"events":[{{"type":"...","summary":"..."}}]}}
Rules: Only extract explicit info. If none, return empty lists. JSON ONLY.

{conversation}
"""

        try:
            from langchain_core.messages import HumanMessage
        except ImportError:
            try:
                from langchain.schema import HumanMessage
            except ImportError:
                logger.error("Could not import HumanMessage from langchain_core.messages or langchain.schema")
                return

        response = llm.invoke([HumanMessage(content=prompt)])

        try:
            content = response.content
            if isinstance(content, list):
                parts = []
                for item in content:
                    if isinstance(item, dict):
                        parts.append(item.get("text") or item.get("content") or json.dumps(item))
                    else:
                        parts.append(str(item))
                content = "\n".join(parts)
            elif not isinstance(content, str):
                content = str(content)

            if "```json" in content:
                content = content.split("```json")[1].split("```")[0].strip()
            elif "```" in content:
                content = content.split("```")[1].split("```")[0].strip()

            json_match = re.search(r"\{.*\}", content, re.DOTALL)
            if json_match:
                content = json_match.group()

            extracted = json.loads(content)

            for fact in extracted.get("facts", []):
                if fact.get("key") and fact.get("value"):
                    self.store_fact(fact["key"], fact["value"], fact.get("category", "personal"))

            for pref in extracted.get("preferences", []):
                if pref.get("key") and pref.get("value"):
                    self.store_preference(pref["key"], pref["value"])

            for event in extracted.get("events", []):
                if event.get("summary"):
                    self.store_event(event.get("type", "general"), event["summary"], {})

            self._sync_to_user_profile(extracted.get("facts", []))
        except Exception as e:
            logger.warning(f"Memory extraction failed: {e}")

    def _sync_to_user_profile(self, facts: list):
        if not facts:
            return
        try:
            from agents.memory_agent.tools.user_profile import UserProfile

            profile_mgr = UserProfile()
            profile = profile_mgr.load()
            changed = False

            key_map = {
                "name": "name",
                "full_name": "full_name",
                "nickname": "nickname",
                "laqab": "nickname",
                "preferred_name": "nickname",
                "age": "age",
                "occupation": "occupation",
                "job": "occupation",
                "work": "occupation",
                "education": "education",
                "degree": "education",
                "university": "education",
                "location": "location",
                "city": "location",
                "country": "location",
                "health": "health_notes",
                "communication_style": "communication_style",
            }

            for fact in facts:
                key = (fact.get("key") or "").lower().strip().replace(" ", "_")
                value = fact.get("value", "")
                if not value:
                    continue

                profile_field = key_map.get(key)
                if profile_field:
                    current = profile.get(profile_field, "")
                    if not current or len(value) > len(str(current)):
                        profile[profile_field] = value
                        changed = True
                        logger.info(f"Profile auto-updated: {profile_field} = {value[:50]}")
                elif fact.get("category") in ("personal", "professional"):
                    custom = profile.get("custom_facts", [])
                    fact_str = f"{key}: {value}"
                    if fact_str not in custom and len(custom) < 20:
                        custom.append(fact_str)
                        profile["custom_facts"] = custom
                        changed = True

            if changed:
                profile_mgr.save(profile)
        except Exception as e:
            logger.debug(f"Profile auto-sync failed: {e}")

    def _is_trivial_conversation(self, conversation: str) -> bool:
        lines = conversation.strip().split("\n")
        total_words = 0
        for line in lines:
            if ":" in line:
                line = line.split(":", 1)[1].strip()
            total_words += len(line.split())

        if total_words < 8:
            return True

        user_part = ""
        for line in lines:
            if line.lower().startswith("user:"):
                user_part = line.split(":", 1)[1].strip().lower()
                break

        if user_part in self._SKIP_PATTERNS:
            return True
        return False
