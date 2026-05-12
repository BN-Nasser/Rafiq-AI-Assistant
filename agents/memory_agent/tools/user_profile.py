import json
import os
import re
from datetime import datetime


class UserProfile:
    """
    Manages the persistent user profile.
    Injected into EVERY prompt — never relies on vector search.
    Stored in data/memory/user_profile.json.
    """

    PROFILE_FILE = "data/memory/user_profile.json"

    PROFILE_SCHEMA = {
        "name": "",
        "full_name": "",
        "nickname": "",
        "nickname_asked": False,
        "personality": "friendly",
        "age": "",
        "language": "Arabic",
        "occupation": "",
        "education": "",
        "location": "",
        "communication_style": "",
        "report_format": "",
        "key_projects": [],
        "important_contacts": [],
        "skills": [],
        "health_notes": "",
        "custom_facts": [],
        "last_updated": ""
    }

    def load(self) -> dict:
        if not os.path.exists(self.PROFILE_FILE):
            return dict(self.PROFILE_SCHEMA)
        try:
            with open(self.PROFILE_FILE, 'r',
                      encoding='utf-8') as f:
                data = json.load(f)
                merged = dict(self.PROFILE_SCHEMA)
                merged.update(data)
                return merged
        except Exception:
            return dict(self.PROFILE_SCHEMA)

    def save(self, profile: dict):
        import tempfile
        os.makedirs(
            os.path.dirname(self.PROFILE_FILE),
            exist_ok=True
        )
        profile["last_updated"] = \
            datetime.now().isoformat()
        fd, tmp_path = tempfile.mkstemp(
            dir=os.path.dirname(self.PROFILE_FILE),
            suffix=".tmp"
        )
        try:
            with os.fdopen(fd, 'w',
                           encoding='utf-8') as f:
                json.dump(profile, f,
                          ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.PROFILE_FILE)
        except Exception as e:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise e

    def update_field(self, key: str, value):
        profile = self.load()
        if key in profile:
            profile[key] = value
            self.save(profile)

    def extract_and_update(self, text: str) -> dict:
        """
        Extract profile fields from text using regex.
        Zero LLM calls — instant pattern matching.
        """
        profile = self.load()
        changed = False

        # --- Name detection ---
        name_patterns = [
            r'(?:my name is|i am called|call me)\s+'
            r'([A-Za-z][A-Za-z\s]{1,30})',
            r'(?:اسمي|أنا)\s+([\u0600-\u06FF\w]+)',
        ]
        full_name_patterns = [
            r'(?:my full name is|full name:)\s+'
            r'([A-Za-z][A-Za-z\s]{4,40})',
            r'اسمي\s+([\u0600-\u06FF\w\s]{5,30})',
        ]

        if not profile.get("full_name"):
            for pattern in full_name_patterns:
                m = re.search(pattern, text,
                              re.IGNORECASE | re.UNICODE)
                if m:
                    name = m.group(1).strip()
                    if len(name.split()) >= 2:
                        profile["full_name"] = name
                        if not profile.get("name"):
                            profile["name"] = \
                                name.split()[0]
                        changed = True
                        break

        if not profile.get("name"):
            for pattern in name_patterns:
                m = re.search(pattern, text,
                              re.IGNORECASE | re.UNICODE)
                if m:
                    profile["name"] = \
                        m.group(1).strip().split()[0]
                    changed = True
                    break

        # --- Nickname detection ---
        nickname_patterns = [
            r'(?:call me|nickname is|my nickname is|prefer to be called)\s+'
            r'([A-Za-z\u0600-\u06FF][A-Za-z\u0600-\u06FF\s]{1,20})',
            r'(?:نادني|ناديني|لقبي|اسمي المستعار|كلمني بـ|كلمني ب)\s+'
            r'([\u0600-\u06FF\w\s]{1,20})',
        ]
        for pattern in nickname_patterns:
            m = re.search(pattern, text,
                          re.IGNORECASE | re.UNICODE)
            if m:
                profile["nickname"] = m.group(1).strip()
                changed = True
                break

        # --- Age detection ---
        age_patterns = [
            r'(?:i am|im)\s+(\d{1,2})\s+years',
            r'(?:my age is|age:)\s+(\d{1,2})',
            r'(?:عمري|عندي)\s+(\d{1,2})\s*(?:سنه|سنة|years?)?',
        ]
        if not profile.get("age"):
            for pattern in age_patterns:
                m = re.search(pattern, text,
                              re.IGNORECASE | re.UNICODE)
                if m:
                    profile["age"] = m.group(1)
                    changed = True
                    break

        # --- Occupation detection ---
        occupation_patterns = [
            r'(?:i work as|i am a|my job is|i work in)\s+'
            r'(.{5,50})(?:\.|,|$)',
            r'(?:أعمل|وظيفتي)\s+(?:في|ك|كـ)?\s*(.{3,40})'
            r'(?:\.|,|$)',
        ]
        if not profile.get("occupation"):
            for pattern in occupation_patterns:
                m = re.search(pattern, text,
                              re.IGNORECASE | re.UNICODE)
                if m:
                    profile["occupation"] = \
                        m.group(1).strip()[:60]
                    changed = True
                    break

        # --- Language detection ---
        arabic_chars = len(
            re.findall(r'[\u0600-\u06FF]', text)
        )
        if arabic_chars > len(text) * 0.3:
            profile["language"] = "Arabic"
            changed = True

        if changed:
            self.save(profile)
        return profile

    def to_prompt_string(self) -> str:
        """
        Returns formatted profile string for LLM system prompt.
        Always injected at the start of every prompt.
        """
        profile = self.load()

        has_content = any([
            profile.get("name"),
            profile.get("occupation"),
            profile.get("age")
        ])
        if not has_content:
            return ""

        lines = [
            "=== USER PROFILE ===",
        ]

        name = profile.get("full_name") or \
               profile.get("name")
        if name:
            lines.append(f"Name: {name}")

        if profile.get("age"):
            lines.append(f"Age: {profile['age']}")

        if profile.get("occupation"):
            lines.append(
                f"Occupation: {profile['occupation']}"
            )

        if profile.get("education"):
            lines.append(
                f"Education: {profile['education']}"
            )

        if profile.get("location"):
            lines.append(
                f"Location: {profile['location']}"
            )

        lang = profile.get("language", "Arabic")
        lines.append(f"Preferred Language: {lang}")

        if profile.get("communication_style"):
            lines.append(
                f"Style: "
                f"{profile['communication_style']}"
            )

        if profile.get("skills"):
            lines.append(
                f"Skills: "
                f"{', '.join(profile['skills'][:5])}"
            )

        if profile.get("key_projects"):
            lines.append(
                f"Current Projects: "
                f"{', '.join(profile['key_projects'][:3])}"
            )

        if profile.get("custom_facts"):
            for fact in profile["custom_facts"][:3]:
                lines.append(f"Note: {fact}")

        lines.append("====================")
        return "\n".join(lines)
