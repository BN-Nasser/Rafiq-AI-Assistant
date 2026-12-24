"""Google's own error text stays out of the calendar's messages and logs.

The message the user sees may name which of his calendars failed, because that
is his own data and tells him what to fix. The provider's text can quote a token,
an account or a request body, so it never travels with it; the log keeps the
exception class only.
"""
import logging

import pytest

import agents.tools.google.calendar_tool as cal_module

SECRET = "token ya29.secret calendar owner someone@example.com"


class _Call:
    def __init__(self, result=None, raises=None):
        self._result = result
        self._raises = raises

    def execute(self):
        if self._raises:
            raise self._raises
        return self._result


class _Events:
    def __init__(self, per_calendar):
        self._per_calendar = per_calendar

    def list(self, calendarId=None, **kwargs):
        outcome = self._per_calendar.get(calendarId)
        if isinstance(outcome, Exception):
            return _Call(raises=outcome)
        return _Call(result=outcome or {"items": []})

    def insert(self, **kwargs):
        return _Call(raises=RuntimeError(SECRET))


class _CalendarList:
    def __init__(self, items, raises=None):
        self._items = items
        self._raises = raises

    def list(self):
        return _Call(result={"items": self._items}, raises=self._raises)


class _Service:
    def __init__(self, calendars, per_calendar=None, list_raises=None):
        self._calendars = calendars
        self._per_calendar = per_calendar or {}
        self._list_raises = list_raises

    def calendarList(self):
        return _CalendarList(self._calendars, raises=self._list_raises)

    def events(self):
        return _Events(self._per_calendar)


def _tool(monkeypatch, tmp_path, service=None, build_raises=None, creds_raise=None):
    token = tmp_path / "gmail_token.json"
    token.write_text("{}", encoding="utf-8")

    def fake_creds(path, *a, **k):
        if creds_raise:
            raise creds_raise
        return object()

    def fake_build(*a, **k):
        if build_raises:
            raise build_raises
        return service

    monkeypatch.setattr(cal_module.Credentials, "from_authorized_user_file", fake_creds)
    monkeypatch.setattr(cal_module, "build", fake_build)
    return cal_module.CalendarTool(token_path=str(token))


def _logged(caplog):
    return " ".join(r.getMessage() for r in caplog.records)


def test_a_failed_calendar_is_named_but_its_error_is_not(tmp_path, monkeypatch, caplog):
    service = _Service(
        calendars=[{"id": "c1", "summary": "Work"},
                   {"id": "c2", "summary": "Holidays"}],
        per_calendar={"c1": {"items": []},
                      "c2": RuntimeError(SECRET)},
    )
    tool = _tool(monkeypatch, tmp_path, service=service)
    with caplog.at_level(logging.DEBUG):
        result = tool.get_upcoming_events_result()
    assert "Holidays" in result["error"]
    assert SECRET not in result["error"]
    logged = _logged(caplog)
    assert SECRET not in logged
    assert "Holidays" not in logged
    assert "RuntimeError" in logged


def test_the_whole_request_failure_is_generic(tmp_path, monkeypatch, caplog):
    service = _Service(calendars=[], list_raises=RuntimeError(SECRET))
    tool = _tool(monkeypatch, tmp_path, service=service)
    with caplog.at_level(logging.DEBUG):
        result = tool.get_upcoming_events_result()
    assert result["ok"] is False
    assert result["error"] == "Google Calendar request failed"
    assert SECRET not in _logged(caplog)
    assert "RuntimeError" in _logged(caplog)


def test_an_unreadable_token_keeps_its_error_out(tmp_path, monkeypatch, caplog):
    tool = _tool(monkeypatch, tmp_path, creds_raise=ValueError(SECRET))
    with caplog.at_level(logging.DEBUG):
        result = tool.get_upcoming_events_result()
    assert result["error"] == "could not open the saved Google token"
    assert SECRET not in _logged(caplog)
    assert "ValueError" in _logged(caplog)


def test_create_event_raises_a_fixed_sentence(tmp_path, monkeypatch, caplog):
    service = _Service(calendars=[{"id": "c1", "summary": "Work"}])
    tool = _tool(monkeypatch, tmp_path, service=service)
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(RuntimeError) as exc:
            tool.create_event("Standup", "2026-12-24T10:00:00",
                              "2026-12-24T11:00:00")
    assert str(exc.value) == "Google Calendar could not create the event"
    assert SECRET not in str(exc.value)
    assert SECRET not in _logged(caplog)
    assert "RuntimeError" in _logged(caplog)
