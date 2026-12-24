"""The old Settings page is gone, and the page it used to drive still works.

ui/js/settings-manager.js was deleted because nothing in ui/index.html renders
what it bound to:

- #login-google-btn, #clear-memory-btn, #reset-onboarding-btn, #reset-wa-btn,
  #wa-qr-container, #wa-status-badge, #wa-init-msg, #wa-qr-img-placeholder,
  #intelligence-settings-container, #model-settings-panel and the .s-nav-btn /
  .s-tab-pane / .integration-card selectors appear in no HTML and are created
  by no other script. The one live-looking id, login-google-btn, is rendered by
  ui/js/connections.js inside the Connections tab, which binds its own handler.
- #settings-modal, #main-settings-btn and #close-settings do exist, but
  ui/js/app.js already opens and closes the modal itself.
- open() called injectIntelligenceControls(), which read a container that is
  not in the markup, so every Settings click threw a TypeError after the modal
  opened.

These checks keep the deletion honest: the file stays gone, the modal and its
tabs are still there, and the Google control still exists in the live page.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = ROOT / "ui"
INDEX = (UI / "index.html").read_text(encoding="utf-8")
CONNECTIONS = (UI / "js" / "connections.js").read_text(encoding="utf-8")
APP = (UI / "js" / "app.js").read_text(encoding="utf-8")


def test_the_dead_settings_file_is_gone():
    assert not (UI / "js" / "settings-manager.js").exists()
    assert "settings-manager.js" not in INDEX
    assert "settingsManager" not in INDEX


def test_nothing_in_the_ui_still_points_at_it():
    for path in UI.rglob("*.js"):
        text = path.read_text(errors="ignore")
        assert "settingsManager" not in text, f"{path.name} still uses window.settingsManager"
    for path in UI.rglob("*.html"):
        assert "settings-manager.js" not in path.read_text(errors="ignore"), path.name


def test_the_settings_modal_and_its_tabs_are_still_there():
    assert 'id="settings-modal"' in INDEX
    assert 'id="main-settings-btn"' in INDEX
    assert 'id="close-settings"' in INDEX
    for tab in ("s-connections", "s-whatsapp", "s-intelligence", "s-memory",
                "s-personality", "s-projects", "s-gamification"):
        assert f'id="{tab}"' in INDEX, f"the {tab} pane is missing"
        assert f'data-tab="{tab}"' in INDEX, f"the {tab} nav item is missing"


def test_the_page_opens_and_closes_the_modal_itself():
    assert "settingsModal.classList.remove('hidden')" in APP
    assert "settingsModal.classList.add('hidden')" in APP


def test_the_google_control_survives_in_the_live_page():
    # rendered by connections.js in the Connections tab, handled there too
    assert "actionId: 'login-google-btn'" in CONNECTIONS
    assert "window.location.href = '/api/gmail/auth'" in CONNECTIONS


def test_no_ui_call_to_the_clear_all_memory_route_is_left():
    for path in UI.rglob("*.js"):
        assert "/api/memory/clear/all" not in path.read_text(errors="ignore"), path.name
