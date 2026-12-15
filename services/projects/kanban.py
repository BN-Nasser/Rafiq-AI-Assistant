import json
from pathlib import Path
from typing import List, Dict

from services.state_file import load_state, save_state

EMPTY_BOARD = {"TODO": [], "DOING": [], "DONE": []}


class KanbanBoard:
    """
    Visual task management (Kanban) for Rafiq's projects.
    Columns: TODO, DOING, DONE.
    """
    def __init__(self, data_path: str = "data/kanban.json"):
        self.data_path = Path(data_path)
        self.data_path.parent.mkdir(parents=True, exist_ok=True)
        self.board, self._writable = load_state(self.data_path, EMPTY_BOARD, label="Kanban")

    def _save(self):
        save_state(self.data_path, self.board, self._writable, label="Kanban")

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
