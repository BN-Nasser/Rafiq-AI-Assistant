import json
from pathlib import Path
from typing import List, Dict

class KanbanBoard:
    """
    Visual task management (Kanban) for Rafiq's projects.
    Columns: TODO, DOING, DONE.
    """
    def __init__(self, data_path: str = "data/kanban.json"):
        self.data_path = Path(data_path)
        self.data_path.parent.mkdir(parents=True, exist_ok=True)
        self.board = self._load()

    def _load(self):
        if self.data_path.exists():
            try:
                return json.loads(self.data_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass
        return {"TODO": [], "DOING": [], "DONE": []}

    def _save(self):
        self.data_path.write_text(json.dumps(self.board, indent=2), encoding="utf-8")

    def add_task(self, title: str, description: str):
        self.board["TODO"].append({"title": title, "description": description})
        self._save()

    def move_task(self, title: str, from_col: str, to_col: str):
        task = next((t for t in self.board[from_col] if t["title"] == title), None)
        if task:
            self.board[from_col].remove(task)
            self.board[to_col].append(task)
            self._save()
            return True
        return False

kanban_board = KanbanBoard()
