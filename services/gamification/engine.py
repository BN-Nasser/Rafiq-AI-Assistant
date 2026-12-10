import json
from pathlib import Path
from datetime import datetime

class GamificationEngine:
    """
    Tracks Rafiq's progress, XP, and Achievements.
    """
    def __init__(self, data_path: str = "data/gamification.json"):
        self.data_path = Path(data_path)
        self.data_path.parent.mkdir(parents=True, exist_ok=True)
        self.state = self._load()

    def _load(self):
        if self.data_path.exists():
            try:
                return json.loads(self.data_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                pass
        return {"xp": 0, "level": 1, "achievements": [], "stats": {}}

    def _save(self):
        self.data_path.write_text(json.dumps(self.state, indent=2), encoding="utf-8")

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
