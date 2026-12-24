from api.routes.integration import merge_integration_status


def test_both_ui_shapes_are_present():
    flat = {"whatsapp": "connected", "gmail": "disconnected", "notion": "connected"}
    rich = {"google": {"connected": True, "scopes": ["calendar"]}, "notion": {"connected": True, "database": "Tasks"}}
    out = merge_integration_status(flat, rich, {"connected": False, "autostart": True})

    # connections.js shape
    assert out["google"]["connected"] is True
    assert out["notion"]["connected"] is True
    assert out["whatsapp"]["connected"] is True
    assert out["companion"]["connected"] is False
    assert out["companion"]["autostart"] is True

    # the flat status/enabled shape the old settings page read
    assert out["google"]["status"] == "connected"
    assert out["google"]["enabled"] is True
    assert out["telegram"]["status"] == "disconnected"

    # extras from the detailed check survive
    assert out["google"]["scopes"] == ["calendar"]
    assert out["notion"]["database"] == "Tasks"

    # the flat map is still available
    assert out["services"]["whatsapp"] == "connected"


def test_google_falls_back_to_gmail_or_calendar():
    out = merge_integration_status({"gmail": "connected"}, {}, {})
    assert out["google"]["connected"] is True
    out2 = merge_integration_status({"calendar": "connected"}, {}, {})
    assert out2["google"]["connected"] is True


def test_empty_inputs_still_produce_every_service():
    out = merge_integration_status({}, {}, {})
    for name in ("google", "notion", "telegram", "whatsapp", "github", "companion"):
        assert out[name]["status"] == "disconnected"
        assert out[name]["enabled"] is True
