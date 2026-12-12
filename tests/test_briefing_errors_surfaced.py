from agents.briefing_agent.core import BriefingCore


def test_failed_sources_are_named_in_the_briefing():
    state = {
        "briefing_tasks_structured": [],
        "briefing_emails": [],
        "briefing_news": [],
        "errors": ["[email] Timeout fetching emails.", "[task_aggregator] Timeout reaching Notion/Calendar."],
    }
    out = BriefingCore().assemble(state)
    text = out["chat_reply"]
    assert "Could not check" in text
    assert "Timeout fetching emails." in text
    assert "Timeout reaching Notion/Calendar." in text


def test_clean_briefing_has_no_error_section():
    state = {"briefing_tasks_structured": [{"title": "a"}], "briefing_emails": [], "briefing_news": []}
    text = BriefingCore().assemble(state)["chat_reply"]
    assert "Could not check" not in text
    assert "1** pending tasks" in text
