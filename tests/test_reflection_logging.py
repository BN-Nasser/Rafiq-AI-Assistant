"""A failed reflection cycle is logged, and the log never carries its content.

The cycle works on the user's recent conversations. Logging the exception is
what makes a failure visible; logging the prompt or the provider's message would
copy private conversation text into the log, so only the exception type and an
HTTP status may appear.

anthropic is a runtime dependency that is not installed in this offline test
environment, so the module is imported against a minimal stand-in.
"""
import logging
import sys
import types

import pytest


def _install_anthropic_stub():
    if "anthropic" in sys.modules:
        return
    mod = types.ModuleType("anthropic")

    class Anthropic:
        def __init__(self, *args, **kwargs):
            self.messages = types.SimpleNamespace(create=lambda **k: None)

    mod.Anthropic = Anthropic
    sys.modules["anthropic"] = mod


_install_anthropic_stub()

import services.memory.subconscious as subconscious_module  # noqa: E402

PRIVATE = "the user's private conversation text"


class _ProviderError(Exception):
    status_code = 529


class _Messages:
    def __init__(self, exc=None, text="a reflection"):
        self.exc = exc
        self.text = text

    def create(self, **kwargs):
        if self.exc:
            raise self.exc
        return types.SimpleNamespace(content=[types.SimpleNamespace(text=self.text)])


class _Client:
    def __init__(self, exc=None, text="a reflection"):
        self.messages = _Messages(exc, text)


class _Query:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *args, **kwargs):
        return self

    def all(self):
        return self.rows


class _DB:
    def __init__(self, rows):
        self.rows = rows

    def query(self, *args, **kwargs):
        return _Query(self.rows)


def _engine(tmp_path, client, rows=None):
    engine = object.__new__(subconscious_module.SubconsciousEngine)
    engine.client = client
    engine.db = _DB(rows if rows is not None else [types.SimpleNamespace(role="user", content=PRIVATE)])
    engine.reflections_dir = tmp_path
    return engine


def _log_text(caplog):
    return "\n".join(r.getMessage() for r in caplog.records)


def test_a_failed_cycle_is_logged(tmp_path, caplog):
    engine = _engine(tmp_path, _Client(exc=_ProviderError("upstream said no")))

    with caplog.at_level(logging.WARNING, logger="Rafiq.Subconscious"):
        engine.run_cycle()  # must not raise

    assert "Reflection cycle failed" in _log_text(caplog)
    assert "_ProviderError" in _log_text(caplog)


def test_the_log_never_contains_the_conversation(tmp_path, caplog):
    engine = _engine(tmp_path, _Client(exc=_ProviderError(PRIVATE)))

    with caplog.at_level(logging.WARNING, logger="Rafiq.Subconscious"):
        engine.run_cycle()

    assert PRIVATE not in _log_text(caplog)
    for record in caplog.records:
        assert PRIVATE not in str(record.args)


def test_a_failed_digest_is_logged_and_reported(tmp_path, caplog):
    engine = _engine(tmp_path, _Client(exc=_ProviderError(PRIVATE)))

    with caplog.at_level(logging.WARNING, logger="Rafiq.Subconscious"):
        out = engine.generate_morning_digest("user-1")

    assert out == "Failed to generate digest."
    assert "Morning digest failed" in _log_text(caplog)
    assert PRIVATE not in _log_text(caplog)


def test_a_working_cycle_still_saves_its_reflection(tmp_path, caplog):
    engine = _engine(tmp_path, _Client(text="short reflection"))

    with caplog.at_level(logging.WARNING, logger="Rafiq.Subconscious"):
        engine.run_cycle()

    saved = list(tmp_path.glob("*.md"))
    assert len(saved) == 1
    assert saved[0].read_text(encoding="utf-8") == "short reflection"
    assert caplog.records == []
