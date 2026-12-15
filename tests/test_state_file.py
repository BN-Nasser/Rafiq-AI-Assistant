"""State files: corrupt or unreadable data is preserved, never silently replaced.

These use synthetic files only. The property under test is what happens to the
original bytes, not what the app prints.
"""
import json

from services.state_file import load_state, save_state


def _backups(path):
    return sorted(p for p in path.parent.glob(f"{path.stem}.corrupt-*"))


def test_first_run_uses_defaults_and_creates_no_backup(tmp_path):
    path = tmp_path / "state.json"

    state, writable = load_state(path, {"xp": 0}, label="Test")

    assert state == {"xp": 0}
    assert writable is True
    assert not path.exists()
    assert _backups(path) == []


def test_valid_state_is_loaded_unchanged(tmp_path):
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"xp": 42, "stats": {"messages": 3}}), encoding="utf-8")

    state, writable = load_state(path, {"xp": 0}, label="Test")

    assert state == {"xp": 42, "stats": {"messages": 3}}
    assert writable is True
    assert _backups(path) == []


def test_corrupt_content_is_kept_aside_not_overwritten(tmp_path):
    path = tmp_path / "state.json"
    original = "{not valid json"
    path.write_text(original, encoding="utf-8")

    state, writable = load_state(path, {"xp": 0}, label="Test")

    assert state == {"xp": 0}
    assert writable is True  # the app keeps working
    backups = _backups(path)
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == original


def test_json_that_is_not_an_object_is_treated_as_corrupt(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('["a", "b"]', encoding="utf-8")

    state, writable = load_state(path, {"xp": 0}, label="Test")

    assert state == {"xp": 0}
    assert writable is True
    assert [b.read_text(encoding="utf-8") for b in _backups(path)] == ['["a", "b"]']


def test_a_read_error_does_not_authorise_overwriting(tmp_path):
    """A file that exists but cannot be read must survive the session untouched."""
    path = tmp_path / "state.json"
    path.mkdir()  # reading a directory raises OSError

    state, writable = load_state(path, {"xp": 0}, label="Test")

    assert state == {"xp": 0}
    assert writable is False
    assert save_state(path, {"xp": 99}, writable, label="Test") is False
    assert path.is_dir()


def test_a_failed_backup_keeps_the_original_and_blocks_saving(tmp_path):
    """If the corrupt file cannot be moved aside, it must stay where it is."""
    import os

    path = tmp_path / "state.json"
    original = "{not valid json"
    path.write_text(original, encoding="utf-8")
    os.chmod(tmp_path, 0o500)  # renaming inside the directory now fails
    try:
        state, writable = load_state(path, {"xp": 0}, label="Test")

        assert state == {"xp": 0}
        assert writable is False
        assert path.read_text(encoding="utf-8") == original
        assert save_state(path, {"xp": 99}, writable, label="Test") is False
        assert path.read_text(encoding="utf-8") == original
    finally:
        os.chmod(tmp_path, 0o700)


def test_save_is_atomic_and_round_trips(tmp_path):
    path = tmp_path / "state.json"

    assert save_state(path, {"xp": 7}, True, label="Test") is True

    assert json.loads(path.read_text(encoding="utf-8")) == {"xp": 7}
    assert list(tmp_path.glob("*.tmp")) == []
    assert load_state(path, {}, label="Test") == ({"xp": 7}, True)


def test_kanban_board_survives_a_corrupt_file(tmp_path):
    from services.projects.kanban import KanbanBoard

    path = tmp_path / "board.json"
    original = '{"TODO": [{"title": "real work"'
    path.write_text(original, encoding="utf-8")

    board = KanbanBoard(str(path))

    assert board.board == {"TODO": [], "DOING": [], "DONE": []}
    assert [b.read_text(encoding="utf-8") for b in _backups(path)] == [original]

    board.add_task("new task", "after recovery")

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["TODO"] == [{"title": "new task", "description": "after recovery"}]
    # the unreadable original is still recoverable
    assert _backups(path)[0].read_text(encoding="utf-8") == original


def test_kanban_board_first_run_writes_normally(tmp_path):
    from services.projects.kanban import KanbanBoard

    path = tmp_path / "board.json"
    board = KanbanBoard(str(path))
    board.add_task("first", "run")

    assert json.loads(path.read_text(encoding="utf-8"))["TODO"][0]["title"] == "first"


def test_gamification_keeps_a_corrupt_file_and_keeps_counting(tmp_path):
    from services.gamification.engine import GamificationEngine

    path = tmp_path / "xp.json"
    original = "not json at all"
    path.write_text(original, encoding="utf-8")

    engine = GamificationEngine(data_path=str(path))

    assert engine.state["xp"] == 0 and engine.state["level"] == 1
    assert [b.read_text(encoding="utf-8") for b in _backups(path)] == [original]

    engine.record_interaction()

    assert engine.state["xp"] == 5
    assert json.loads(path.read_text(encoding="utf-8"))["xp"] == 5


def test_gamification_does_not_write_over_an_unreadable_file(tmp_path):
    from services.gamification.engine import GamificationEngine

    path = tmp_path / "xp.json"
    path.mkdir()

    engine = GamificationEngine(data_path=str(path))
    engine.record_interaction()

    assert path.is_dir()
