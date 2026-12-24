"""A calendar that could not be read must not read as an empty calendar.

CalendarTool returned [] for a missing token, a token it could not open, a
failed request, and a genuinely empty month. The aggregator therefore logged
"Google Calendar: 0 events" and the briefing showed a clear day. The tool now
reports the reason alongside the events, and the aggregator keeps it in
last_errors, which the briefing renders under "Could not check:".
"""
import types

import agents.tools.google.calendar_tool as cal_module
import agents.tools.tasks.aggregator as agg_module


class _Call:
    """Stands in for a googleapiclient request object."""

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

    def calendarList(self):
        return _CalendarList(self._calendars)

    def events(self):
        return _Events(self._per_calendar)


def _event(event_id, summary):
    return {
        "id": event_id,
        "summary": summary,
        "start": {"dateTime": "2026-12-17T10:00:00+02:00"},
        "end": {"dateTime": "2026-12-17T11:00:00+02:00"},
    }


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


def test_missing_token_is_reported_not_empty(tmp_path, monkeypatch):
    tool = cal_module.CalendarTool(token_path=str(tmp_path / "absent.json"))
    result = tool.get_upcoming_events_result()
    assert result["ok"] is False
    assert result["events"] == []
    assert "no saved Google token" in result["error"]
    assert result["configured"] is False
    # the old entry point keeps its shape
    assert tool.get_upcoming_events() == []


def test_unreadable_token_is_reported(tmp_path, monkeypatch):
    tool = _tool(monkeypatch, tmp_path, creds_raise=ValueError("bad json"))
    result = tool.get_upcoming_events_result()
    assert result["ok"] is False
    assert "could not open the saved Google token" in result["error"]
    # Google's text can quote the token or the account, so it stays out of the
    # message the user sees.
    assert "bad json" not in result["error"]
    # the token is there, so this is a failure worth reporting, not a setup hint
    assert result["configured"] is True


def test_failed_request_is_reported(tmp_path, monkeypatch):
    tool = _tool(monkeypatch, tmp_path, build_raises=RuntimeError("no network"))
    result = tool.get_upcoming_events_result()
    assert result["ok"] is False
    # A failure while opening the token or building the client is reported as
    # that, and Google's text ("no network") does not travel with it.
    assert "could not open the saved Google token" in result["error"]
    assert "no network" not in result["error"]


def test_success_returns_events_and_no_error(tmp_path, monkeypatch):
    service = _Service(
        calendars=[{"id": "c1", "summary": "Work"}],
        per_calendar={"c1": {"items": [_event("e1", "Standup")]}},
    )
    tool = _tool(monkeypatch, tmp_path, service=service)
    result = tool.get_upcoming_events_result()
    assert result["ok"] is True
    assert result["error"] is None
    assert [e["title"] for e in result["events"]] == ["Standup"]


def test_empty_calendar_is_a_success_not_an_error(tmp_path, monkeypatch):
    service = _Service(calendars=[{"id": "c1", "summary": "Work"}], per_calendar={"c1": {"items": []}})
    tool = _tool(monkeypatch, tmp_path, service=service)
    result = tool.get_upcoming_events_result()
    assert result["ok"] is True
    assert result["events"] == []
    assert result["error"] is None


def test_partial_read_keeps_events_and_names_the_failure(tmp_path, monkeypatch):
    service = _Service(
        calendars=[{"id": "c1", "summary": "Work"}, {"id": "c2", "summary": "Holidays"}],
        per_calendar={
            "c1": {"items": [_event("e1", "Standup")]},
            "c2": RuntimeError("calendar is gone"),
        },
    )
    tool = _tool(monkeypatch, tmp_path, service=service)
    result = tool.get_upcoming_events_result()
    assert result["ok"] is True
    assert [e["title"] for e in result["events"]] == ["Standup"]
    # The calendar's name is his own data and tells him what to fix; the
    # provider's error text does not travel with it.
    assert "Holidays" in result["error"]
    assert "calendar is gone" not in result["error"]


def test_every_calendar_failing_is_not_a_clear_month(tmp_path, monkeypatch):
    service = _Service(
        calendars=[{"id": "c1", "summary": "Work"}],
        per_calendar={"c1": RuntimeError("quota exceeded")},
    )
    tool = _tool(monkeypatch, tmp_path, service=service)
    result = tool.get_upcoming_events_result()
    assert result["ok"] is False
    assert "no calendar could be read" in result["error"]
    assert "Work" in result["error"]
    assert "quota exceeded" not in result["error"]


def _aggregator(monkeypatch):
    agg = agg_module.TaskAggregator()
    agg._cache = None
    agg._cache_time = 0
    monkeypatch.setattr(agg, "_save_cache", lambda tasks: None)
    monkeypatch.setattr(agg, "_fetch_local_md", lambda: [])
    monkeypatch.setattr(agg, "_fetch_notion", lambda config: [])
    monkeypatch.setattr(agg, "_fetch_schedule", lambda config: [])
    return agg


def test_aggregator_keeps_calendar_failure_reason(monkeypatch):
    class _Broken:
        def __init__(self, *a, **k):
            pass

        def get_upcoming_events_result(self, limit=10):
            return {"ok": False, "events": [], "configured": True,
                    "error": "Google Calendar request failed: connection reset"}

        def get_upcoming_events(self, limit=10):
            return []

    monkeypatch.setattr(cal_module, "CalendarTool", _Broken)
    agg = _aggregator(monkeypatch)
    agg.fetch_all({})
    # The failure still has to show up, so a broken calendar never reads as a
    # clear day. It now names the source instead of repeating the tool's error
    # text, which can quote a calendar name or a request detail.
    assert agg.last_errors == ["Google Calendar could not be read."]


def test_aggregator_does_not_nag_when_google_was_never_connected(monkeypatch):
    """No token means the feature was never set up, not that a check failed."""

    class _NotConfigured:
        def __init__(self, *a, **k):
            pass

        def get_upcoming_events_result(self, limit=10):
            return {"ok": False, "events": [], "configured": False,
                    "error": "no saved Google token at data/gmail_token.json"}

        def get_upcoming_events(self, limit=10):
            return []

    monkeypatch.setattr(cal_module, "CalendarTool", _NotConfigured)
    agg = _aggregator(monkeypatch)
    agg.fetch_all({})
    assert agg.last_errors == []


def test_aggregator_stays_quiet_when_calendar_is_read(monkeypatch):
    class _Healthy:
        def __init__(self, *a, **k):
            pass

        def get_upcoming_events_result(self, limit=10):
            return {"ok": True, "events": [], "error": None, "configured": True}

        def get_upcoming_events(self, limit=10):
            return []

    monkeypatch.setattr(cal_module, "CalendarTool", _Healthy)
    agg = _aggregator(monkeypatch)
    agg.fetch_all({})
    assert not any("Google Calendar" in e for e in agg.last_errors)
