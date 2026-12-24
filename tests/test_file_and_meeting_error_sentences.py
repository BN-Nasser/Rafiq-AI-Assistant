"""The file and meeting screens say what went wrong in our words.

A pandas error quotes the cell or the column it choked on, which is the user's
own data, and a meeting bot error can quote the room URL. The user is the one
who fixes a broken CSV by hand, so the sentence still has to say what to look
at: a missing column by name, values that are not numbers, or a file that moved.
"""
import asyncio
import logging

import agents.file_agent.core as file_core
import agents.tools.jitsi.bot as jitsi_bot
import api.routes.meeting as meeting_route
import services.file.analyzer as analyzer

SECRET = "the user's private cell value 42,000 and column 'salary'"


def test_a_missing_file_says_it_moved():
    assert file_core.read_failure_sentence(FileNotFoundError(SECRET)) == (
        "The file is no longer at that path."
    )


def test_a_missing_column_is_named():
    sentence = file_core.read_failure_sentence(KeyError("Target"))
    assert sentence == "The file has no column named Target."


def test_an_odd_key_is_not_printed():
    for key in ("column 'a,b' not found", "a b c", "x" * 40, "", 17):
        sentence = file_core.read_failure_sentence(KeyError(key))
        assert sentence == file_core.READ_FAILED
        assert SECRET not in sentence


def test_values_that_are_not_numbers_are_named():
    assert file_core.read_failure_sentence(
        ValueError(SECRET)
    ) == "Some values could not be read as numbers."


def test_anything_else_falls_back_to_the_generic_sentence():
    assert file_core.read_failure_sentence(RuntimeError(SECRET)) == file_core.READ_FAILED
    assert SECRET not in file_core.READ_FAILED


def test_analyze_file_reports_the_sentence_not_the_error(tmp_path, monkeypatch, caplog):
    path = tmp_path / "data.csv"
    path.write_text("a,b\n1,2\n", encoding="utf-8")

    def boom(*a, **k):
        raise ValueError(SECRET)

    monkeypatch.setattr(file_core.pd, "read_csv", boom)
    with caplog.at_level(logging.DEBUG):
        result = file_core.FileCore().analyze_file(str(path), "menu")
    assert result.error == "Some values could not be read as numbers."
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert SECRET not in logged
    assert "ValueError" in logged


def test_the_eda_task_message_is_a_plain_sentence(monkeypatch):
    def boom(**kwargs):
        raise RuntimeError(SECRET)

    monkeypatch.setattr(analyzer, "run_eda", boom)

    class _Tasks:
        def __init__(self):
            self.messages = []

        def create_task(self):
            return "t1"

        def update_task(self, task_id, message, progress=0, **kwargs):
            self.messages.append(message)

    tasks = _Tasks()
    analyzer.FileService(tasks)._process_eda_task("t1", None, None, None, {})
    assert tasks.messages[-1] == "Failed: the analysis stopped unexpectedly."


def test_the_bot_status_failure_is_a_plain_sentence(monkeypatch):
    def boom():
        raise RuntimeError(SECRET)

    monkeypatch.setattr(jitsi_bot, "get_jitsi_bot", boom)
    out = asyncio.run(meeting_route.jitsi_bot_status())
    assert out == {"state": "error", "error": "The meeting status could not be read."}
