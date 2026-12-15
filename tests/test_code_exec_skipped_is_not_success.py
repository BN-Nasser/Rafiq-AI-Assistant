"""Code that never ran must not be reported as a successful run.

Both backends used to answer a missing JavaScript runtime with exit code 0 and a
SKIPPED marker in stdout. The code agent treats exit code 0 as success, so it
told the user the run succeeded and passed the marker text off as the output.
"""
import asyncio
import shutil

from services.execution import backends


class _DockerWithClient(backends.DockerBackend):
    """A Docker backend that thinks Docker is up, without needing a daemon."""

    def __init__(self):
        self.image = "python:3.11-slim"
        self.client = object()


def test_local_javascript_without_node_is_not_success(monkeypatch):
    monkeypatch.setenv(backends.LOCAL_EXEC_ENV, "1")
    monkeypatch.setattr(shutil, "which", lambda name: None)

    res = asyncio.run(backends.LocalBackend().execute("console.log(1)", "javascript"))

    assert res.exit_code != 0
    assert "SKIPPED_EXECUTION" in res.stderr
    assert "console.log(1)" in res.stderr
    assert res.stdout == ""


def test_container_javascript_without_node_is_not_success():
    res = asyncio.run(_DockerWithClient().execute("console.log(1)", "javascript"))

    assert res.exit_code != 0
    assert "SKIPPED_EXECUTION_IN_CONTAINER" in res.stderr
    assert "console.log(1)" in res.stderr
    assert res.stdout == ""


def test_python_still_reports_its_real_exit_code(monkeypatch):
    """The fix must not change what an actual run reports."""
    monkeypatch.setenv(backends.LOCAL_EXEC_ENV, "1")

    res = asyncio.run(backends.LocalBackend().execute("print(6*7)", "python"))

    assert res.exit_code == 0
    assert res.stdout.strip() == "42"


def test_a_failing_python_run_still_reports_its_exit_code(monkeypatch):
    monkeypatch.setenv(backends.LOCAL_EXEC_ENV, "1")

    res = asyncio.run(backends.LocalBackend().execute("raise SystemExit(3)", "python"))

    assert res.exit_code == 3
