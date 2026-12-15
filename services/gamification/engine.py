import json
from pathlib import Path
from datetime import datetime

from services.state_file import load_state, save_state

EMPTY_STATE = {"xp": 0, "level": 1, "achievements": [], "stats": {}}


class GamificationEngine:
    """
    Tracks Rafiq's progress, XP, and Achievements.
    """
    def __init__(self, data_path: str = "data/gamification.json"):
        self.data_path = Path(data_path)
        self.data_path.parent.mkdir(parents=True, exist_ok=True)
        self.state, self._writable = load_state(self.data_path, EMPTY_STATE, label="Gamification")

    def _save(self):
        save_state(self.data_path, self.state, self._writable, label="Gamification")

    def add_xp(self, amount: int, reason: str):
        self.state["xp"] += amount
        # Level up logic (every 1000 XP)
        new_level = (self.state["xp"] // 1000) + 1
        if new_level > self.state["level"]:
            self.state["level"] = new_level
            # Trigger level up event
        self._save()
        return {"xp": self.state["xp"], "level": self.state["level"]}

    def unlock_achievement(self, name: str, description: str):
        if name not in [a["name"] for a in self.state["achievements"]]:
            self.state["achievements"].append({
                "name": name,
                "description": description,
                "unlocked_at": datetime.now().isoformat()
            })
            self._save()
            return True
        return False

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
        self._save()
        return {"xp": self.state["xp"], "level": self.state["level"]}


gamification_engine = GamificationEngine()
