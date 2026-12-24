"""A calendar read that failed is not a calendar with nothing in it.

/api/integrations/calendar/events answered with a bare list, and
IntegrationService.get_calendar_events dropped the tool's own verdict
({"ok", "events", "error", "configured"}) and returned result["events"].
So an unread calendar, a calendar Google never connected and a genuinely
empty month all arrived at the browser as [] and the calendar drew them the
same way, saying "No events scheduled for today."

The route now answers a failed read with 502 and a code instead of a list.
The UI reads a list as real events, so anything else means "could not be
checked" (or "not connected"), and the two cases get different words.
"""
import asyncio
import sys
import types

import pytest

import api.routes.integration as integ_api
from services.integration import platform_manager as pm


def _route_result(payload):
    """Run the endpoint with integ_svc.get_calendar_events returning payload."""
    original = integ_api.integ_svc.get_calendar_events

    async def fake():
        return payload

    integ_api.integ_svc.get_calendar_events = fake
    try:
        return asyncio.run(integ_api.api_integrations_calendar_events())
    finally:
        integ_api.integ_svc.get_calendar_events = original


def test_events_are_returned_as_a_plain_list():
    out = _route_result({"events": [{"summary": "Standup"}], "ok": True, "configured": True})
    assert out == [{"summary": "Standup"}]


def test_a_failed_read_is_not_an_empty_list():
    out = _route_result({"events": [], "ok": False, "configured": True})
    assert getattr(out, "status_code", None) == 502
    assert b"calendar_read_failed" in out.body


def test_a_calendar_that_was_never_connected_says_so():
    out = _route_result({"events": [], "ok": False, "configured": False})
    assert getattr(out, "status_code", None) == 502
    assert b"calendar_not_connected" in out.body


def test_no_error_text_reaches_the_browser():
    out = _route_result({"events": [], "ok": False, "configured": True})
    assert b"Traceback" not in out.body and b"token" not in out.body.lower()


def _service_with_tool(result):
    """IntegrationService.get_calendar_events with a stubbed CalendarTool."""
    class FakeCal:
        def __init__(self, *a, **k):
            pass

        def get_upcoming_events_result(self, limit=100):
            return result

    fake_mod = types.SimpleNamespace(CalendarTool=FakeCal)
    saved = sys.modules.get("agents.tools.google.calendar_tool")
    sys.modules["agents.tools.google.calendar_tool"] = fake_mod
    try:
        svc = pm.IntegrationService()
        return asyncio.run(svc.get_calendar_events())
    finally:
        if saved is None:
            sys.modules.pop("agents.tools.google.calendar_tool", None)
        else:
            sys.modules["agents.tools.google.calendar_tool"] = saved


def test_service_passes_the_tools_verdict_through():
    out = _service_with_tool({"ok": False, "events": [], "error": "boom", "configured": False})
    assert out == {"events": [], "ok": False, "configured": False}


def test_service_keeps_events_on_a_partial_read():
    out = _service_with_tool({"ok": True, "events": [{"summary": "A"}], "error": "one page missed", "configured": True})
    assert out["ok"] is True and out["events"] == [{"summary": "A"}]


def test_the_calendar_ui_reads_a_non_list_as_could_not_be_checked():
    """The UI side of the same contract (source-shape: no JS runner here)."""
    import pathlib

    ui = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "calendar.js").read_text(encoding="utf-8")
    assert "if (Array.isArray(res))" in ui, "a non-list response is not recognised as a failed read"
    assert "calendar_not_connected" in ui, "the not-connected case has no words of its own"
    assert "could not be checked just now" in ui
    # the old behaviour: a failed fetch became an empty list
    assert "if (this.eventsFailed) this.events = local;" in ui
