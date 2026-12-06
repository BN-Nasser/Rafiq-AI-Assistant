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
            except json.JSONDecodeError:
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

gamification_engine = GamificationEngine()
