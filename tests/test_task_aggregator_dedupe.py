from agents.tools.tasks.aggregator import TaskAggregator


def test_dedupe_merges_notion_string_source_without_crashing():
    """Notion tasks used to carry source as a bare string; merging one crashed."""
    agg = TaskAggregator()
    tasks = [
        {"title": "Send the report", "source": "notion", "due": "2026-12-20"},
        {"title": "send  the report", "source": ["calendar"], "due": "2026-12-15"},
    ]
    out = agg._deduplicate(tasks)
    assert len(out) == 1
    assert sorted(out[0]["source"]) == ["calendar", "notion"]
    assert out[0]["due"] == "2026-12-15"  # earlier date wins


def test_dedupe_survives_missing_title():
    agg = TaskAggregator()
    out = agg._deduplicate([{"source": ["local"]}, {"title": "Other", "source": ["local"]}])
    assert len(out) == 2


def test_notion_normalize_uses_source_list():
    from agents.tools.notion.notion_tool import NotionTool

    task = NotionTool()._normalize({"id": "1", "title": "T"})
    assert task["source"] == ["notion"]
