"""
tests/test_webhooks_and_meeting.py — Tests for webhook endpoints & meeting upload API.

Verifies:
1. POST /api/meeting/upload accepts multipart audio.
2. POST /webhook/telegram accepts text, voice, and photo payloads.
3. POST /webhook/whatsapp accepts text and voice payloads.
4. Channel adapter normalisation (from_telegram / from_whatsapp).
"""
import os
import sys
import json
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


# ─── Fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def test_client():
    """Create a FastAPI TestClient backed by the real Rafiq app."""
    from fastapi.testclient import TestClient
    from config.server import app
    return TestClient(app, raise_server_exceptions=False)


# ═══════════════════════════════════════════════════════════════════════════════
#  1. Webhook / Telegram
# ═══════════════════════════════════════════════════════════════════════════════

class TestTelegramWebhook:
    """POST /webhook/telegram endpoint tests."""

    def test_text_message(self, test_client):
        """Simple text message payload should return 200 + status 'received'."""
        payload = {
            "update_id": 1,
            "message": {
                "text": "مرحبا",
                "from": {"id": 123},
                "chat": {"id": 123},
            },
        }
        res = test_client.post("/webhook/telegram", json=payload)
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "received"
        assert body["type"] == "text"

    def test_voice_message(self, test_client):
        """Payload with 'voice' key should be classified as voice."""
        payload = {
            "update_id": 2,
            "message": {
                "from": {"id": 123},
                "chat": {"id": 123},
                "voice": {"file_id": "FAKE_VOICE_ID", "duration": 5},
            },
        }
        res = test_client.post("/webhook/telegram", json=payload)
        assert res.status_code == 200
        body = res.json()
        assert body["type"] == "voice"

    def test_photo_message(self, test_client):
        """Payload with 'photo' key should be classified as photo."""
        payload = {
            "update_id": 3,
            "message": {
                "from": {"id": 123},
                "chat": {"id": 123},
                "photo": [{"file_id": "FAKE_PHOTO_ID", "width": 800, "height": 600}],
            },
        }
        res = test_client.post("/webhook/telegram", json=payload)
        assert res.status_code == 200
        assert res.json()["type"] == "photo"

    def test_empty_payload(self, test_client):
        """Empty / minimal payload should still return 200 (best-effort)."""
        res = test_client.post("/webhook/telegram", json={"update_id": 99})
        assert res.status_code == 200


# ═══════════════════════════════════════════════════════════════════════════════
#  2. Webhook / WhatsApp
# ═══════════════════════════════════════════════════════════════════════════════

class TestWhatsAppWebhook:
    """POST /webhook/whatsapp endpoint tests."""

    def test_text_entry(self, test_client):
        """Simple text entry should be acknowledged."""
        payload = {
            "entry": [
                {
                    "from": "***REMOVED***@c.us",
                    "body": "مرحبا يا رفيق",
                    "hasMedia": False,
                }
            ]
        }
        res = test_client.post("/webhook/whatsapp", json=payload)
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "received"
        assert body["count"] == 1

    def test_voice_entry(self, test_client):
        """Voice / audio entry should be detected."""
        payload = {
            "entry": [
                {
                    "from": "***REMOVED***@c.us",
                    "body": "",
                    "hasMedia": True,
                    "media": {"mimetype": "audio/ogg; codecs=opus", "data": ""},
                }
            ]
        }
        res = test_client.post("/webhook/whatsapp", json=payload)
        assert res.status_code == 200

    def test_flat_payload_no_entry(self, test_client):
        """If bridge sends flat dict (no 'entry' wrapper), should still work."""
        payload = {
            "from": "***REMOVED***@c.us",
            "body": "test flat",
            "hasMedia": False,
        }
        res = test_client.post("/webhook/whatsapp", json=payload)
        assert res.status_code == 200


# ═══════════════════════════════════════════════════════════════════════════════
#  3. Meeting Upload
# ═══════════════════════════════════════════════════════════════════════════════

class TestMeetingUpload:
    """POST /api/meeting/upload endpoint tests."""

    def test_upload_no_file(self, test_client):
        """Missing file should return 422 (FastAPI validation)."""
        res = test_client.post("/api/meeting/upload")
        assert res.status_code == 422  # Unprocessable Entity

    def test_upload_txt_file(self, test_client):
        """Uploading a non-audio file should still be accepted
        (MeetingAgent decides what to do with it)."""
        fake_content = b"Meeting transcript text content here."
        res = test_client.post(
            "/api/meeting/upload",
            files={"file": ("notes.txt", fake_content, "text/plain")},
            data={"title": "Test Meeting"},
        )
        # May error because MeetingAgent can't process raw text bytes,
        # but the endpoint itself should respond with JSON, not crash.
        assert res.status_code == 200
        body = res.json()
        assert body["status"] in ("ok", "error")


# ═══════════════════════════════════════════════════════════════════════════════
#  4. Channel Adapter Unit Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestChannelAdapter:
    """Unit tests for integrations/channel_adapter.py normalisation."""

    def test_from_telegram_text(self):
        from integrations.channel_adapter import from_telegram
        update = {
            "message": {
                "text": "Hello Rafiq",
                "from": {"id": 42},
                "chat": {"id": 42},
            }
        }
        std = from_telegram(update)
        assert std.user_input == "Hello Rafiq"
        assert std.channel == "telegram"
        assert std.sender_id == "42"
        assert std.is_voice is False

    def test_from_telegram_voice(self):
        from integrations.channel_adapter import from_telegram
        update = {
            "message": {
                "from": {"id": 42},
                "chat": {"id": 42},
                "voice": {"file_id": "VOICE123", "duration": 10},
            }
        }
        std = from_telegram(update)
        assert std.is_voice is True
        assert std.has_files is True
        assert std.files[0]["type"] == "voice"

    def test_from_whatsapp_text(self):
        from integrations.channel_adapter import from_whatsapp
        payload = {"body": "مرحبا", "from": "***REMOVED***@c.us", "hasMedia": False}
        std = from_whatsapp(payload)
        assert std.user_input == "مرحبا"
        assert std.channel == "whatsapp"
        assert std.is_voice is False

    def test_from_whatsapp_voice(self):
        from integrations.channel_adapter import from_whatsapp
        payload = {
            "body": "",
            "from": "***REMOVED***@c.us",
            "hasMedia": True,
            "media": {"mimetype": "audio/ogg; codecs=opus", "data": ""},
        }
        std = from_whatsapp(payload)
        assert std.is_voice is True
        assert std.has_files is True

    def test_normalize_reply_text_string(self):
        from integrations.channel_adapter import _normalize_reply_text
        assert _normalize_reply_text("Hello World") == "Hello World"

    def test_normalize_reply_text_empty(self):
        from integrations.channel_adapter import _normalize_reply_text
        assert _normalize_reply_text("") == ""
        assert _normalize_reply_text(None) == ""

    def test_normalize_reply_text_list(self):
        from integrations.channel_adapter import _normalize_reply_text
        result = _normalize_reply_text([{"text": "A"}, {"content": "B"}])
        assert "A" in result
        assert "B" in result


# ═══════════════════════════════════════════════════════════════════════════════
#  5. Jitsi Bot Unit Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestJitsiBotUnit:
    """Unit tests for the Jitsi bot components."""

    def test_bot_session_defaults(self):
        from agents.tools.jitsi.bot import BotSession, BotState
        session = BotSession()
        assert session.state == BotState.IDLE
        assert session.room_url == ""
        assert session.error is None
        assert len(session.session_id) == 12

    def test_bot_state_enum(self):
        from agents.tools.jitsi.bot import BotState
        assert BotState.IDLE == "idle"
        assert BotState.RECORDING == "recording"
        assert BotState.IN_MEETING == "in_meeting"

    def test_jitsi_integration_create_room(self):
        from agents.tools.jitsi import JitsiIntegration
        jitsi = JitsiIntegration()
        room = jitsi.create_room("test-room")
        assert room["room_name"] == "test-room"
        assert "meet.jit.si/test-room" in room["join_url"]
        assert room["platform"] == "Jitsi Meet"

    def test_jitsi_integration_random_room(self):
        from agents.tools.jitsi import JitsiIntegration
        room = JitsiIntegration.create_random_room()
        assert room["join_url"].startswith("https://meet.jit.si/rafiq-")

    def test_bot_singleton(self):
        from agents.tools.jitsi.bot import get_jitsi_bot
        bot1 = get_jitsi_bot()
        bot2 = get_jitsi_bot()
        assert bot1 is bot2

    def test_bot_initial_status(self):
        from agents.tools.jitsi.bot import get_jitsi_bot
        bot = get_jitsi_bot()
        status = bot.get_status()
        assert status["active"] is False

    def test_live_join_detect_platform(self):
        # Import the class directly to avoid heavy meeting_agent.__init__ chain
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "live_join",
            os.path.join(ROOT, "agents", "meeting_agent", "tools", "live_join.py"),
        )
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
        except Exception:
            pytest.skip("live_join dependencies not available")
        lj = mod.MeetingLiveJoin()
        assert lj._detect_platform("https://meet.jit.si/room") == "jitsi"
        assert lj._detect_platform("https://meet.google.com/abc") == "google_meet"
        assert lj._detect_platform("https://zoom.us/j/123") == "zoom"
        assert lj._detect_platform("https://my-jitsi.example.com/room") == "jitsi"


# ═══════════════════════════════════════════════════════════════════════════════
#  6. Jitsi API Endpoint Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestJitsiAPI:
    """Tests for the Jitsi bot REST API endpoints."""

    def test_jitsi_status(self, test_client):
        """GET /api/meeting/jitsi/status should return bot status."""
        res = test_client.get("/api/meeting/jitsi/status")
        assert res.status_code == 200
        body = res.json()
        assert "state" in body

    def test_jitsi_join_no_url(self, test_client):
        """POST /api/meeting/jitsi/join without room_url should return 400."""
        res = test_client.post("/api/meeting/jitsi/join", json={})
        assert res.status_code == 400
        assert "room_url" in res.json().get("error", "")

    def test_jitsi_leave_no_session(self, test_client):
        """POST /api/meeting/jitsi/leave without active session should return 404."""
        res = test_client.post("/api/meeting/jitsi/leave", json={})
        assert res.status_code == 404
