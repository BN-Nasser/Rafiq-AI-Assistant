"""The integration status probe must not block the event loop.

get_all_status() runs on every /api/integrations/status poll, which the UI does
on a timer. Its companion check shells out to pgrep. Run inline it stalls every
other request for as long as the subprocess takes, and without a timeout it can
stall indefinitely.
"""
import asyncio
import subprocess
import threading
import types

from services.integration import platform_manager


def _status(monkeypatch, fake_run):
    monkeypatch.setattr(platform_manager.subprocess, "run", fake_run)
    return asyncio.run(platform_manager.IntegrationService().get_all_status())


def test_companion_probe_runs_off_the_event_loop(monkeypatch):
    seen = {}

    def fake_run(args, **kwargs):
        seen["thread"] = threading.current_thread()
        seen["timeout"] = kwargs.get("timeout")
        return types.SimpleNamespace(returncode=0, stdout="4242\n")

    out = _status(monkeypatch, fake_run)

    assert out["companion"]["connected"] is True
    # asyncio.run drives the loop on this thread; the probe must not run on it.
    assert seen["thread"] is not threading.main_thread()
    assert seen["timeout"] is not None


def test_a_probe_that_times_out_reports_disconnected(monkeypatch):
    def boom(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="pgrep", timeout=2)

    out = _status(monkeypatch, boom)

    assert out["companion"]["connected"] is False


def test_no_companion_process_means_disconnected(monkeypatch):
    out = _status(monkeypatch, lambda *a, **k: types.SimpleNamespace(returncode=1, stdout=""))

    assert out["companion"]["connected"] is False


def test_a_running_companion_is_reported_connected(monkeypatch):
    out = _status(monkeypatch, lambda *a, **k: types.SimpleNamespace(returncode=0, stdout="77\n"))

    assert out["companion"]["connected"] is True
