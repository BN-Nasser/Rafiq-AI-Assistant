"""Fresh-install robustness (offline, no keys, no services).

config/config.json is gitignored, so a fresh clone has none. Nothing on the
boot path may crash when it is missing - it must fall back to defaults.
"""


def test_model_router_without_config_json():
    from utils.model_router import get_model_router
    assert get_model_router(force_reload=True) is not None


def test_gateway_without_config_json():
    import integrations.gateway.gateway as gw_mod
    gw_mod._gateway_instance = None
    try:
        assert gw_mod.get_gateway() is not None
    finally:
        gw_mod._gateway_instance = None


def test_server_channels_guard_config_json():
    from pathlib import Path
    src = Path("config/routes/channels.py").read_text(encoding="utf-8")
    assert "config_path.exists()" in src
