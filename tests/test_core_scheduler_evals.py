"""Proactive scheduler + agent-behavior evals for the core policy."""
from datetime import datetime

from core.approvals import DEFAULT_POLICY, Decision
from core.scheduler import ProactiveCheck, ProactivePlanner, default_checks


def test_quiet_hours_wrap_midnight():
    check = ProactiveCheck("briefing", "0 8 * * *", "x")
    planner = ProactivePlanner([check])
    assert planner.in_quiet_hours(check, datetime(2026, 12, 22, 23, 30))
    assert planner.in_quiet_hours(check, datetime(2026, 12, 22, 6, 0))
    assert not planner.in_quiet_hours(check, datetime(2026, 12, 22, 8, 0))


def test_notify_dedupes_per_day():
    check = ProactiveCheck("briefing", "0 8 * * *", "x")
    planner = ProactivePlanner([check])
    when = datetime(2026, 12, 22, 8, 0)
    assert planner.should_notify(check, when)
    assert not planner.should_notify(check, when)


def test_default_checks_present():
    names = {c.name for c in default_checks()}
    assert {"morning-briefing", "evening-review", "health-check"} <= names


# --- behavior evals: premium agent decisions on realistic requests ---
EVAL_CASES = [
    ("search my emails about the invoice", Decision.ALLOW),
    ("summarize today's calendar", Decision.ALLOW),
    ("draft a reply to Ahmed", Decision.ALLOW),
    ("send the reply to Ahmed", Decision.ALLOW),      # standing grant
    ("publish the Docker image", Decision.ALLOW),     # standing grant
    ("delete the old backup", Decision.ASK),          # deletion always asks
    ("revoke the GitHub token", Decision.ASK),
    ("امسح الصور القديمة", Decision.ASK),
]


def test_agent_behavior_evals():
    for request, expected in EVAL_CASES:
        assert DEFAULT_POLICY.decide(request) is expected, request
