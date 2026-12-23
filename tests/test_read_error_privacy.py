"""A read that fails answers a fixed sentence, not the library's own text.

A pandas read error quotes the value it choked on, which is a cell from the
user's own file, and a memory-store error can quote the memory it was reading.
Both pages get a fixed sentence; the log gets the error type.
"""
import asyncio
import logging

import api.routes.file as file_route
import api.routes.memory_graph as graph_route

SECRET = "could not convert string to float: 'the user's own cell value'"


def test_a_failed_eda_read_reports_a_fixed_sentence(monkeypatch, tmp_path, caplog):
    path = tmp_path / "data.csv"
    path.write_text("a,b\n1,2\n", encoding="utf-8")

    def boom(*args, **kwargs):
        raise ValueError(SECRET)

    monkeypatch.setattr(file_route, "open_allowed", boom)
    monkeypatch.setattr(
        file_route, "resolve_allowed", lambda p: tmp_path / "data.csv"
    )
    request = file_route.EDARequest(file_path=str(path))
    with caplog.at_level(logging.ERROR):
        result = asyncio.run(file_route.api_file_eda_run(request))

    assert result["status"] == "error"
    assert result["message"] == file_route.READ_FAILED
    assert SECRET not in result["message"]
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert SECRET not in logged
    assert "ValueError" in logged


def test_a_missing_memory_install_is_named_without_the_library_text(monkeypatch):
    def boom():
        raise ImportError("no module named chromadb at /home/user/x")

    monkeypatch.setattr(graph_route, "_manager", boom)
    result = asyncio.run(graph_route.memory_graph(limit=5))
    assert result["live"] is False
    assert result["error"] == graph_route.MEMORY_NOT_INSTALLED
    assert "/home/user/x" not in result["error"]


def test_a_failed_memory_graph_read_reports_a_fixed_sentence(monkeypatch, caplog):
    def boom(*args, **kwargs):
        raise RuntimeError(SECRET)

    monkeypatch.setattr(graph_route, "_read_layers", boom)
    monkeypatch.setattr(graph_route, "_manager", lambda: object())
    with caplog.at_level(logging.ERROR):
        result = asyncio.run(graph_route.memory_graph(limit=5))

    assert result["live"] is False
    assert result["error"] == graph_route.MEMORY_UNAVAILABLE
    assert SECRET not in result["error"]
    assert result["nodes"] == [] and result["edges"] == []
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert SECRET not in logged
    assert "RuntimeError" in logged
