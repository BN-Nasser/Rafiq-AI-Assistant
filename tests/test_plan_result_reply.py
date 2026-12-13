from config.routes.tasks import plan_result_reply


def test_all_done_is_reported_as_complete():
    text = plan_result_reply({"total": 2, "done": 2, "failed": 0, "skipped": 0})
    assert text.startswith("✅")
    assert "Done: 2/2" in text


def test_skipped_steps_are_not_called_complete():
    text = plan_result_reply({"total": 3, "done": 1, "failed": 0, "skipped": 2})
    assert text.startswith("⚠️")
    assert "Needs you" in text and "2/3" in text


def test_failures_are_reported():
    text = plan_result_reply({"total": 2, "done": 1, "failed": 1, "skipped": 0})
    assert text.startswith("⚠️")
    assert "Failed: 1/2" in text


def test_log_is_appended():
    text = plan_result_reply({"total": 1, "done": 1}, ["✅ step (done)"])
    assert "**Log:**" in text and "✅ step (done)" in text
