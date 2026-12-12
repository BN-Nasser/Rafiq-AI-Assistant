from integrations.gateway.security import SecurityGuard


def _guard(monkeypatch, owner="201234567890"):
    if owner is None:
        monkeypatch.delenv("WHATSAPP_OWNER_NUMBER", raising=False)
    else:
        monkeypatch.setenv("WHATSAPP_OWNER_NUMBER", owner)
    return SecurityGuard({"security": {"dm_policy": "owner_only"}})


def test_owner_number_from_env_is_recognised_with_whatsapp_suffix(monkeypatch):
    guard = _guard(monkeypatch)
    assert guard.check_access("whatsapp", "201234567890@c.us") == (True, "owner")


def test_other_numbers_are_not_owner(monkeypatch):
    guard = _guard(monkeypatch)
    allowed, reason = guard.check_access("whatsapp", "201999999999@c.us")
    assert allowed is False
    assert reason == "unauthorized"


def test_no_owner_configured_still_fails_closed(monkeypatch):
    guard = _guard(monkeypatch, owner=None)
    allowed, reason = guard.check_access("whatsapp", "201234567890@c.us")
    assert allowed is False
