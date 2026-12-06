"""Gateway SecurityGuard must fail closed when a channel has no owner IDs."""
import pytest

from integrations.gateway.security import SecurityGuard


def _guard(config=None):
    return SecurityGuard(config or {})


def test_no_owners_default_policy_blocks_everyone(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_ALLOWED_USERS", "")
    monkeypatch.setenv("DISCORD_OWNER_ID", "")
    guard = _guard({"security": {"dm_policy": "owner_only"}})
    allowed, reason = guard.check_access("telegram", "some-random-user")
    assert allowed is False
    assert reason == "unauthorized"


def test_no_owners_pairing_policy_issues_pairing_code(monkeypatch):
    monkeypatch.setenv("TELEGRAM_ALLOWED_USERS", "")
    monkeypatch.setenv("DISCORD_OWNER_ID", "")
    guard = _guard({"security": {"dm_policy": "pairing"}})
    allowed, reason = guard.check_access("telegram", "some-random-user")
    assert allowed is False
    assert reason.startswith("pairing:")


def test_configured_owner_still_allowed(monkeypatch):
    monkeypatch.setenv("TELEGRAM_ALLOWED_USERS", "111, 222")
    guard = _guard({})
    assert guard.check_access("telegram", "222") == (True, "owner")
    allowed, _ = guard.check_access("telegram", "999")
    assert allowed is False


def test_open_policy_stays_open(monkeypatch):
    monkeypatch.setenv("TELEGRAM_ALLOWED_USERS", "")
    monkeypatch.setenv("DISCORD_OWNER_ID", "")
    guard = _guard({"security": {"dm_policy": "open"}})
    assert guard.check_access("telegram", "anyone") == (True, "open_policy")
