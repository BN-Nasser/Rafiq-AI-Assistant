import json
import os
import shutil
import tempfile
from datetime import datetime
from typing import Dict, List
from utils.parsing import safe_int


SOURCES_FILE = "data/scout/sources.json"

DEFAULT_BLOCKED_SOURCES = [
    "reddit.com",
    "quora.com",
    "pinterest.com",
    "facebook.com",
    "twitter.com",
    "instagram.com",
    "tiktok.com",
    "buzzfeed.com",
    "clickbait-news.com",
    "aol.com",
    "msn.com",
    "indiatimes.com",
    "yahoo.com",
    "nanopass.org",
    "dailymail.co.uk",
    "tmz.com",
]


class SourceManagerTool:
    def __init__(self):
        os.makedirs("data/scout", exist_ok=True)
        # Why the sources file could not be read, and whether writing over it
        # is safe. A silent reset to defaults would take the user's interests
        # and blocked sources with it.
        self.load_error = ""
        self._writable = True
        self.data = self._load()

    def _load(self) -> Dict:
        data = {
            "user_trusted": [],
            "user_blocked": [],
            "user_field": "",
            "sub_fields": [],
            "interests": [],
            "max_topics": 20,
        }
        if os.path.exists(SOURCES_FILE):
            try:
                with open(SOURCES_FILE, "r", encoding="utf-8") as f:
                    file_data = json.load(f)
                if not isinstance(file_data, dict):
                    raise ValueError("the sources file does not hold a settings object")
                data.update(file_data)
            except Exception as e:
                self.load_error = str(e)
                if not self._preserve_unreadable_file():
                    self._writable = False
        return data

    def _preserve_unreadable_file(self) -> bool:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = f"{SOURCES_FILE}.corrupt-{stamp}"
        try:
            shutil.copy2(SOURCES_FILE, backup)
            return True
        except OSError:
            return False

    def _save(self) -> bool:
        """Write the sources file atomically. False means it was not written."""
        if not self._writable:
            return False
        path = os.path.abspath(SOURCES_FILE)
        tmp = ""
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            fd, tmp = tempfile.mkstemp(
                dir=os.path.dirname(path) or ".",
                prefix=f".{os.path.basename(path)}.",
                suffix=".tmp",
            )
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
            tmp = ""
            return True
        except OSError:
            return False
        finally:
            if tmp and os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass

    def set_user_field(self, field: str, sub_fields: List[str] = []) -> bool:
        """Save the field and say whether it was written."""
        self.data["user_field"] = field
        self.data["sub_fields"] = sub_fields
        return self._save()

    def get_user_field(self) -> Dict:
        return {"field": self.data.get("user_field", ""), "sub_fields": self.data.get("sub_fields", [])}

    def set_interests_config(self, interests: List[str], max_topics: int = 20) -> bool:
        """Save interests and max_topics. False means they were not written."""
        self.data["interests"] = [i.strip() for i in interests if i.strip()]
        max_topics_int = safe_int(max_topics, 20)

        # Clamp to a reasonable range to prevent accidental overloads.
        if max_topics_int < 1:
            max_topics_int = 1
        if max_topics_int > 100:
            max_topics_int = 100

        self.data["max_topics"] = max_topics_int
        return self._save()

    def get_interests_config(self) -> Dict:
        try:
            max_topics_int = int(self.data.get("max_topics", 20))
        except Exception:
            max_topics_int = 20

        if max_topics_int < 1:
            max_topics_int = 1
        if max_topics_int > 100:
            max_topics_int = 100
        return {
            "interests": self.data.get("interests", []),
            "max_topics": max_topics_int
        }

    def set_interests(self, interests: List[str]) -> bool:
        self.data["interests"] = [i.strip() for i in interests if i.strip()]
        return self._save()

    def get_interests(self) -> List[str]:
        return self.data.get("interests", [])

    def add_trusted(self, domain: str) -> str:
        domain = self._clean_domain(domain)
        if domain not in self.data["user_trusted"]:
            self.data["user_trusted"].append(domain)
            if domain in self.data["user_blocked"]:
                self.data["user_blocked"].remove(domain)
            if not self._save():
                return f"Could not save: {domain} was not added to trusted sources"
            return f"Added {domain} to trusted sources"
        return f"{domain} already trusted"

    def add_blocked(self, domain: str) -> str:
        domain = self._clean_domain(domain)
        if domain not in self.data["user_blocked"]:
            self.data["user_blocked"].append(domain)
            if domain in self.data["user_trusted"]:
                self.data["user_trusted"].remove(domain)
            if not self._save():
                return f"Could not save: {domain} was not added to blocked sources"
            return f"Added {domain} to blocked sources"
        return f"{domain} already blocked"

    def remove_trusted(self, domain: str) -> str:
        domain = self._clean_domain(domain)
        if domain in self.data["user_trusted"]:
            self.data["user_trusted"].remove(domain)
            if not self._save():
                return f"Could not save: {domain} is still in trusted sources"
            return f"Removed {domain} from trusted"
        return f"{domain} not found in trusted"

    def remove_blocked(self, domain: str) -> str:
        domain = self._clean_domain(domain)
        if domain in self.data["user_blocked"]:
            self.data["user_blocked"].remove(domain)
            if not self._save():
                return f"Could not save: {domain} is still in blocked sources"
            return f"Removed {domain} from blocked"
        return f"{domain} not found in blocked"

    def get_all_trusted(self) -> List[str]:
        from agents.scout_agent.tools.search_tool import DEFAULT_TRUSTED_SOURCES
        return list(set(DEFAULT_TRUSTED_SOURCES + self.data.get("user_trusted", [])))

    def get_all_blocked(self) -> List[str]:
        return list(set(DEFAULT_BLOCKED_SOURCES + self.data.get("user_blocked", [])))

    def _clean_domain(self, domain: str) -> str:
        domain = domain.strip()
        domain = domain.replace("https://", "")
        domain = domain.replace("http://", "")
        domain = domain.replace("www.", "")
        domain = domain.split("/")[0]
        return domain.lower()

    def get_status(self) -> Dict:
        return {
            "field": self.data.get("user_field", ""),
            "sub_fields": self.data.get("sub_fields", []),
            "user_trusted": self.data.get("user_trusted", []),
            "user_blocked": self.data.get("user_blocked", []),
            "total_trusted": len(self.get_all_trusted()),
            "total_blocked": len(self.get_all_blocked()),
        }
