"""A failed presentation says so without quoting the deck.

The preview and render routes put the generator's exception text in the log and
in the response body. That text can quote the request it was working on, so
only the category is logged now and the user gets a fixed sentence.
"""
import asyncio
import json
import logging

import pytest

from agents.presentation_agent import agent as pres_agent
from config.routes import presentation as pres_route

SECRET = "QUARTERLY-SALARY-FIGURES-sentinel"


class BoomAgent:
    def __init__(self, *args, **kwargs):
        pass

    async def generate_presentation(self, request):
        raise RuntimeError(SECRET)

    def render_final(self, slides, template, export_format):
        raise RuntimeError(SECRET)


class GoodAgent:
    def __init__(self, *args, **kwargs):
        pass

    async def generate_presentation(self, request):
        return {"slides": [{"title": "One"}]}

    def render_final(self, slides, template, export_format):
        return {"path": "/tmp/deck.pptx", "slides": len(slides)}


def _records(caplog):
    return [r for r in caplog.records if r.name == "Rafiq.Server"]


def test_a_preview_failure_says_nothing_about_the_deck(monkeypatch, caplog):
    monkeypatch.setattr(pres_agent, "PresentationAgent", BoomAgent)

    with caplog.at_level(logging.DEBUG, logger="Rafiq.Server"):
        response = asyncio.run(pres_route.presentation_preview(
            pres_route.PresentationPreviewRequest(user_request=SECRET)
        ))

    assert response.status_code == 500
    body = json.loads(response.body)
    assert body["error"] == "The presentation could not be built. Nothing was saved."
    assert SECRET not in response.body.decode("utf-8")
    for record in _records(caplog):
        assert record.exc_info is None
        assert SECRET not in record.getMessage()
        assert "RuntimeError" in record.getMessage()


def test_a_render_failure_says_nothing_about_the_deck(monkeypatch, caplog):
    monkeypatch.setattr(pres_agent, "PresentationAgent", BoomAgent)

    with caplog.at_level(logging.DEBUG, logger="Rafiq.Server"):
        response = asyncio.run(pres_route.presentation_render(
            pres_route.PresentationRenderRequest(
                slides_json={"slides": [{"text": SECRET}]}, template="default", export_format="pptx"
            )
        ))

    assert response.status_code == 500
    message = json.loads(response.body)["error"]
    assert message == "The presentation could not be rendered."
    # A render can fail after a file was written (the temp markdown, or part of
    # the output), so the reply must not claim that nothing was saved.
    assert "saved" not in message.lower()
    assert "nothing" not in message.lower()
    assert SECRET not in response.body.decode("utf-8")
    for record in _records(caplog):
        assert record.exc_info is None
        assert SECRET not in record.getMessage()


def test_a_working_preview_and_render_are_unchanged(monkeypatch):
    monkeypatch.setattr(pres_agent, "PresentationAgent", GoodAgent)

    preview = asyncio.run(pres_route.presentation_preview(
        pres_route.PresentationPreviewRequest(user_request="a deck")
    ))
    assert preview == {"slides": [{"title": "One"}]}

    rendered = asyncio.run(pres_route.presentation_render(
        pres_route.PresentationRenderRequest(
            slides_json={"slides": [{"title": "One"}]}, template="default", export_format="pptx"
        )
    ))
    assert rendered["path"] == "/tmp/deck.pptx"


def test_the_render_message_claims_nothing_about_files():
    """Pins the wording: a failed render may have left a file behind."""
    import inspect
    source = inspect.getsource(pres_route.presentation_render)
    assert "could not be rendered." in source
    assert "Nothing was saved" not in source
