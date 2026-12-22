import json
from pathlib import Path
from datetime import datetime

from services.state_file import load_state, save_state

EMPTY_STATE = {"xp": 0, "level": 1, "achievements": [], "stats": {}}


class GamificationEngine:
    """
    Tracks Rafiq's progress, XP, and Achievements.
    """
    # Said in chat when the numbers shown are only in memory. The level and XP
    # are displayed to the user, so a failed save must not look like progress.
    NOT_STORED = (
        "Your progress could not be saved this time, so these numbers may not "
        "survive a restart."
    )

    def __init__(self, data_path: str = "data/gamification.json"):
        self.data_path = Path(data_path)
        self.data_path.parent.mkdir(parents=True, exist_ok=True)
        self.state, self._writable = load_state(self.data_path, EMPTY_STATE, label="Gamification")
        self._save_ok = True

    def _save(self) -> bool:
        """Write the state. False means the numbers shown are only in memory."""
        self._save_ok = save_state(
            self.data_path, self.state, self._writable, label="Gamification"
        )
        return self._save_ok

    def storage_warning(self) -> str:
        """A plain sentence when progress is not being stored, else ""."""
        return "" if self._save_ok else self.NOT_STORED

    def add_xp(self, amount: int, reason: str):
        self.state["xp"] += amount
        # Level up logic (every 1000 XP)
        new_level = (self.state["xp"] // 1000) + 1
        if new_level > self.state["level"]:
            self.state["level"] = new_level
            # Trigger level up event
        saved = self._save()
        return {"xp": self.state["xp"], "level": self.state["level"], "saved": saved}

    def unlock_achievement(self, name: str, description: str) -> bool:
        """True only when the achievement is new and was written to disk."""
        if name in [a["name"] for a in self.state["achievements"]]:
            return False
        self.state["achievements"].append({
            "name": name,
            "description": description,
            "unlocked_at": datetime.now().isoformat()
        })
        return self._save()

    # Achievements earned by number of answered messages.
    _MESSAGE_MILESTONES = (
        (1, "First Conversation", "You sent your first message to Rafiq."),
        (100, "Regular", "100 conversations with Rafiq."),
        (1000, "Power User", "1,000 conversations with Rafiq."),
    )
    XP_PER_MESSAGE = 5

    def record_interaction(self):
        """Called once per answered message: +XP, message count, milestone achievements."""
        stats = self.state.setdefault("stats", {})
        stats["messages"] = int(stats.get("messages", 0)) + 1
        self.state["xp"] = int(self.state.get("xp", 0)) + self.XP_PER_MESSAGE
        self.state["level"] = max(int(self.state.get("level", 1)), self.state["xp"] // 1000 + 1)
        have = {a.get("name") for a in self.state.setdefault("achievements", [])}
        for count, name, desc in self._MESSAGE_MILESTONES:
            if stats["messages"] >= count and name not in have:
                self.state["achievements"].append({
                    "name": name, "description": desc,
                    "unlocked_at": datetime.now().isoformat(),
                })
        saved = self._save()
        return {"xp": self.state["xp"], "level": self.state["level"], "saved": saved}


gamification_engine = GamificationEngine()
