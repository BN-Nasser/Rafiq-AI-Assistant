"""GET /api/system/runtime answers three booleans and nothing else.

The Intelligence tab shows whether the sandbox, the screen tools and the browser
can run. The endpoint must not become a way to probe the machine: no versions,
no paths, no environment values, and it never starts or downloads anything.
"""
import asyncio
import sys
import types

import api.routes.system as system_routes


def _fake_docker(raises=None):
    module = types.ModuleType("docker")

    class _Client:
        def ping(self):
            if raises:
                raise raises
            return True

    module.from_env = lambda *a, **k: _Client()
    return module


def test_docker_available_means_the_docker_backend(monkeypatch):
    monkeypatch.setitem(sys.modules, "docker", _fake_docker())
    state, backend = system_routes._docker_state()
    assert state == "available"
    assert backend == "docker"


def test_docker_daemon_down_is_unavailable(monkeypatch):
    monkeypatch.setitem(sys.modules, "docker", _fake_docker(RuntimeError("no daemon")))
    state, backend = system_routes._docker_state()
    assert state == "unavailable"
    assert backend == "local"


def test_docker_not_installed_is_unavailable(monkeypatch):
    monkeypatch.setitem(sys.modules, "docker", None)
    state, backend = system_routes._docker_state()
    assert state == "unavailable"
    assert backend == "local"


def test_an_unexpected_docker_error_is_unknown(monkeypatch):
    class _Broken:
        def __init__(self, *a, **k):
            raise RuntimeError("import blew up")

    monkeypatch.setitem(
        sys.modules, "agents.code_agent.tools.sandbox_manager",
        types.SimpleNamespace(SandboxManager=_Broken),
    )
    state, backend = system_routes._docker_state()
    assert (state, backend) == ("unknown", "unknown")


def test_screen_state_maps_the_check_without_its_reason(monkeypatch):
    import agents.computer_use_agent.tools.screen as screen

    monkeypatch.setattr(screen, "_check_screenshot_deps", lambda: (True, ""))
    assert system_routes._screen_state() == "available"

    monkeypatch.setattr(
        screen, "_check_screenshot_deps",
        lambda: (False, "No display server available (DISPLAY not set)"),
    )
    assert system_routes._screen_state() == "unavailable"

    def boom():
        raise RuntimeError("check broke")

    monkeypatch.setattr(screen, "_check_screenshot_deps", boom)
    assert system_routes._screen_state() == "unknown"


def test_browser_without_playwright_is_unavailable(monkeypatch):
    monkeypatch.setitem(sys.modules, "playwright", None)
    assert system_routes._browser_state() == "unavailable"


def test_browser_present_via_a_system_binary(monkeypatch):
    monkeypatch.setitem(sys.modules, "playwright", types.ModuleType("playwright"))
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/google-chrome")
    assert system_routes._browser_state() == "available"


def test_browser_playwright_only_is_unavailable(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "playwright", types.ModuleType("playwright"))
    monkeypatch.setattr("shutil.which", lambda name: None)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert system_routes._browser_state() == "unavailable"


def test_the_response_carries_states_only(monkeypatch):
    monkeypatch.setattr(system_routes, "_docker_state", lambda: ("available", "docker"))
    monkeypatch.setattr(system_routes, "_screen_state", lambda: "unavailable")
    monkeypatch.setattr(system_routes, "_browser_state", lambda: "unknown")
    body = asyncio.run(system_routes.api_system_runtime())
    assert body == {
        "docker": {"state": "available", "backend": "docker"},
        "screen": {"state": "unavailable"},
        "browser": {"state": "unknown"},
    }
    allowed = {"available", "unavailable", "unknown"}
    assert body["docker"]["state"] in allowed
    assert body["screen"]["state"] in allowed
    assert body["browser"]["state"] in allowed
    assert body["docker"]["backend"] in {"docker", "local", "unknown"}


def test_a_hanging_check_becomes_unknown(monkeypatch):
    import time

    def slow():
        time.sleep(0.5)
        return "available"

    monkeypatch.setattr(system_routes, "_screen_state", slow)
    monkeypatch.setattr(system_routes, "_docker_state", lambda: ("available", "docker"))
    monkeypatch.setattr(system_routes, "_browser_state", lambda: "available")
    monkeypatch.setattr(system_routes, "_RUNTIME_CHECK_TIMEOUT", 0.01)
    body = asyncio.run(system_routes.api_system_runtime())
    assert body["screen"]["state"] == "unknown"
