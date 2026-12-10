"""
agents/tools/jitsi/bot.py — Jitsi Headless Bot (Playwright)

Joins a Jitsi meeting as "Rafiq AI" using a headless Chromium browser,
captures remote audio via WebRTC MediaRecorder, and on leave, feeds
the recording to MeetingAgent for structured minute extraction.

Usage:
    bot = JitsiBot()
    await bot.join("https://meet.jit.si/my-room")
    # ... meeting happens ...
    result = await bot.leave()   # → MeetingResult with minutes
"""

import asyncio
import logging
import os
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────────
_UPLOADS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "data" / "uploads"
_DISPLAY_NAME = "Rafiq AI 🤖"


class BotState(str, Enum):
    IDLE = "idle"
    JOINING = "joining"
    IN_MEETING = "in_meeting"
    RECORDING = "recording"
    LEAVING = "leaving"
    PROCESSING = "processing"
    DONE = "done"
    ERROR = "error"


@dataclass
class BotSession:
    """Tracks one bot-in-meeting lifecycle."""
    session_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    room_url: str = ""
    state: BotState = BotState.IDLE
    joined_at: float = 0.0
    recording_path: str = ""
    error: Optional[str] = None
    participants: int = 0
    meeting_result: Optional[Dict[str, Any]] = None


# ── JavaScript injected into the Jitsi page ──────────────────────────────────
# Records all remote audio tracks into a single WebM/Opus file via MediaRecorder.

_JS_RECORDER_SETUP = """
() => {
    if (window.__rafiqRecorder) return 'already_setup';

    const audioCtx = new AudioContext();
    const dest = audioCtx.createMediaStreamDestination();
    window.__rafiqAudioCtx = audioCtx;
    window.__rafiqDest = dest;
    window.__rafiqChunks = [];

    // Hook into RTCPeerConnection to capture remote tracks automatically
    const origAddTrack = RTCPeerConnection.prototype.addTrack;
    const origOnTrack = Object.getOwnPropertyDescriptor(RTCPeerConnection.prototype, 'ontrack');

    // Patch global to capture future connections
    const _origPC = window.RTCPeerConnection;
    window.RTCPeerConnection = function(...args) {
        const pc = new _origPC(...args);
        pc.addEventListener('track', (e) => {
            if (e.track.kind === 'audio') {
                try {
                    const source = audioCtx.createMediaStreamSource(new MediaStream([e.track]));
                    source.connect(dest);
                    console.log('[Rafiq] Connected remote audio track:', e.track.id);
                } catch(err) {
                    console.warn('[Rafiq] Track connect error:', err);
                }
            }
        });
        return pc;
    };
    window.RTCPeerConnection.prototype = _origPC.prototype;

    // Also capture tracks from existing audio/video elements
    setTimeout(() => {
        document.querySelectorAll('audio, video').forEach(el => {
            if (el.srcObject) {
                el.srcObject.getAudioTracks().forEach(track => {
                    try {
                        const source = audioCtx.createMediaStreamSource(new MediaStream([track]));
                        source.connect(dest);
                        console.log('[Rafiq] Connected element audio track');
                    } catch(e) {}
                });
            }
        });
    }, 3000);

    // Start MediaRecorder on the mixed destination stream
    const recorder = new MediaRecorder(dest.stream, {
        mimeType: 'audio/webm;codecs=opus',
        audioBitsPerSecond: 64000,
    });
    recorder.ondataavailable = (e) => {
        if (e.data.size > 0) window.__rafiqChunks.push(e.data);
    };
    recorder.start(5000);  // Collect data every 5 seconds
    window.__rafiqRecorder = recorder;
    console.log('[Rafiq] Audio recorder started');
    return 'setup_ok';
}
"""

_JS_STOP_AND_EXPORT = """
() => {
    return new Promise((resolve, reject) => {
        const recorder = window.__rafiqRecorder;
        if (!recorder) { reject('no_recorder'); return; }

        recorder.onstop = () => {
            const blob = new Blob(window.__rafiqChunks, { type: 'audio/webm' });
            const reader = new FileReader();
            reader.onloadend = () => resolve(reader.result);  // base64 data URL
            reader.onerror = () => reject('read_error');
            reader.readAsDataURL(blob);
        };
        recorder.stop();
    });
}
"""

_JS_GET_PARTICIPANT_COUNT = """
() => {
    // Jitsi DOM: participant thumbnails
    const thumbs = document.querySelectorAll('[class*="videocontainer"], [class*="participant"], [id*="participant"]');
    return thumbs.length || 1;
}
"""


class JitsiBot:
    """
    Headless Chromium bot that joins a Jitsi meeting, records audio,
    and produces structured meeting minutes on exit.

    Lifecycle: join() → (meeting runs) → leave() → MeetingResult
    """

    def __init__(self):
        self._session: Optional[BotSession] = None
        self._browser = None
        self._page = None
        self._context = None
        self._playwright = None
        self._monitor_task: Optional[asyncio.Task] = None

    # ── Public API ────────────────────────────────────────────────────────────

    @property
    def session(self) -> Optional[BotSession]:
        return self._session

    @property
    def is_active(self) -> bool:
        return self._session is not None and self._session.state in (
            BotState.IN_MEETING, BotState.RECORDING, BotState.JOINING
        )

    async def join(self, room_url: str, display_name: str = _DISPLAY_NAME) -> BotSession:
        """Join a Jitsi meeting room. Returns the session handle."""
        if self.is_active:
            raise RuntimeError(f"Bot already in meeting: {self._session.room_url}")

        session = BotSession(room_url=room_url)
        session.state = BotState.JOINING
        self._session = session

        try:
            await self._launch_browser(room_url, display_name)
            session.state = BotState.IN_MEETING
            session.joined_at = time.time()

            # Start audio recording (state only claims RECORDING if it really started)
            if await self._start_recording():
                session.state = BotState.RECORDING
            else:
                session.state = BotState.IN_MEETING
                session.error = "recording_unavailable"

            # Background monitor for participant count, etc.
            self._monitor_task = asyncio.create_task(self._monitor_loop())

            logger.info(f"[JitsiBot] Joined meeting: {room_url} (session={session.session_id})")
            return session

        except Exception as e:
            session.state = BotState.ERROR
            session.error = str(e)
            logger.error(f"[JitsiBot] Join failed: {e}")
            await self._cleanup()
            raise

    async def leave(self, analyze: bool = True) -> Dict[str, Any]:
        """
        Leave the meeting, stop recording, and optionally analyze the recording.
        Returns: {"session": ..., "analysis": MeetingResult or None}
        """
        if not self._session:
            return {"error": "No active session"}

        session = self._session
        session.state = BotState.LEAVING
        logger.info(f"[JitsiBot] Leaving meeting (session={session.session_id})")

        # Cancel monitor
        if self._monitor_task:
            self._monitor_task.cancel()

        # Stop recording and export audio
        recording_path = await self._stop_recording()
        session.recording_path = recording_path

        # Close browser
        await self._cleanup()

        # Analyze if requested
        analysis = None
        if analyze and recording_path and os.path.exists(recording_path):
            session.state = BotState.PROCESSING
            analysis = await self._analyze_recording(recording_path)
            session.meeting_result = analysis
        elif analyze:
            logger.warning("[JitsiBot] No recording to analyze for session=%s", session.session_id)

        session.state = BotState.DONE
        self._session = None  # Allow new sessions

        return {
            "session_id": session.session_id,
            "room_url": session.room_url,
            "duration_sec": round(time.time() - session.joined_at) if session.joined_at else 0,
            "recording_path": recording_path,
            "recorded": bool(recording_path),
            "analysis": analysis,
            "note": "" if recording_path else "no audio was captured, so there was nothing to analyze",
        }

    def get_status(self) -> Dict[str, Any]:
        """Get current bot status."""
        if not self._session:
            return {"state": BotState.IDLE, "active": False}
        s = self._session
        return {
            "state": s.state,
            "active": self.is_active,
            "session_id": s.session_id,
            "room_url": s.room_url,
            "duration_sec": round(time.time() - s.joined_at) if s.joined_at else 0,
            "participants": s.participants,
            "error": s.error,
        }

    # ── Internal: Browser ─────────────────────────────────────────────────────

    async def _launch_browser(self, room_url: str, display_name: str):
        """Launch headless Chromium and join the Jitsi room."""
        from playwright.async_api import async_playwright

        self._playwright = await async_playwright().start()

        # Chromium args for WebRTC in headless mode
        args = [
            "--use-fake-ui-for-media-stream",       # Auto-allow media permissions
            "--use-fake-device-for-media-stream",    # Provide fake cam/mic
            "--disable-web-security",
            "--autoplay-policy=no-user-gesture-required",
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-infobars",
            "--disable-dev-shm-usage",
        ]

        self._browser = await self._playwright.chromium.launch(
            headless=True,
            args=args,
        )

        self._context = await self._browser.new_context(
            permissions=["microphone", "camera"],
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
        )

        self._page = await self._context.new_page()

        # Navigate to room
        # Add config overrides via URL hash for Jitsi
        config_params = (
            "#config.prejoinPageEnabled=false"
            "&config.startWithAudioMuted=true"
            "&config.startWithVideoMuted=true"
            "&config.disableDeepLinking=true"
            f"&userInfo.displayName={display_name}"
        )
        full_url = f"{room_url}{config_params}"

        logger.info(f"[JitsiBot] Navigating to: {full_url}")
        await self._page.goto(full_url, wait_until="domcontentloaded", timeout=30000)
        await self._page.wait_for_timeout(3000)

        # Try to set display name if a pre-join screen appears
        try:
            name_input = self._page.locator("input[id='prlocation-display-name'], input[placeholder*='name' i], input[aria-label*='name' i]")
            if await name_input.count() > 0:
                await name_input.first.fill(display_name)
                await self._page.wait_for_timeout(500)
        except Exception:
            pass

        # Click "Join" button if present
        for join_selector in [
            "button:has-text('Join')",
            "button:has-text('انضم')",
            "[data-testid='prejoin.joinMeeting']",
            "button.prejoin-btn",
            "#oReJoinButton",
        ]:
            try:
                btn = self._page.locator(join_selector)
                if await btn.count() > 0:
                    await btn.first.click()
                    logger.info(f"[JitsiBot] Clicked join button: {join_selector}")
                    break
            except Exception:
                continue

        # Wait for meeting to load
        await self._page.wait_for_timeout(5000)
        logger.info("[JitsiBot] Meeting page loaded")

    async def _start_recording(self) -> bool:
        """Inject JS MediaRecorder to capture remote audio.

        Returns True only when the recorder is actually running, so callers never
        report a recording that does not exist.
        """
        if not self._page:
            return False
        try:
            result = await self._page.evaluate(_JS_RECORDER_SETUP)
            logger.info(f"[JitsiBot] Recorder setup: {result}")
            return result in ("setup_ok", "already_setup")
        except Exception as e:
            logger.warning(f"[JitsiBot] Recorder setup failed: {e}")
            return False

    async def _stop_recording(self) -> str:
        """Stop recording, extract audio data, save to file."""
        if not self._page:
            return ""

        _UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        output_path = str(_UPLOADS_DIR / f"jitsi_{uuid.uuid4().hex}.webm")

        try:
            data_url = await self._page.evaluate(_JS_STOP_AND_EXPORT)
            if data_url and data_url.startswith("data:"):
                import base64
                # Strip "data:audio/webm;base64," prefix
                _, b64_data = data_url.split(",", 1)
                raw_bytes = base64.b64decode(b64_data)
                with open(output_path, "wb") as f:
                    f.write(raw_bytes)
                file_size = os.path.getsize(output_path)
                logger.info(f"[JitsiBot] Recording saved: {output_path} ({file_size} bytes)")
                if file_size < 100:
                    logger.warning("[JitsiBot] Recording too small — may be empty")
                return output_path
        except Exception as e:
            logger.error(f"[JitsiBot] Recording export failed: {e}")

        return ""

    async def _monitor_loop(self):
        """Background task: periodically check participant count."""
        while self.is_active and self._page:
            try:
                count = await self._page.evaluate(_JS_GET_PARTICIPANT_COUNT)
                if self._session:
                    self._session.participants = count
                await asyncio.sleep(10)
            except asyncio.CancelledError:
                break
            except Exception:
                await asyncio.sleep(10)

    async def _cleanup(self):
        """Close browser resources."""
        try:
            if self._page:
                await self._page.close()
        except Exception:
            pass
        try:
            if self._context:
                await self._context.close()
        except Exception:
            pass
        try:
            if self._browser:
                await self._browser.close()
        except Exception:
            pass
        try:
            if self._playwright:
                await self._playwright.stop()
        except Exception:
            pass
        self._page = None
        self._context = None
        self._browser = None
        self._playwright = None

    # ── Internal: Analysis ────────────────────────────────────────────────────

    async def _analyze_recording(self, recording_path: str) -> Optional[Dict[str, Any]]:
        """Pass recording through MeetingAgent for structured analysis."""
        try:
            from agents.meeting_agent.core import MeetingAgent

            agent = MeetingAgent()
            with open(recording_path, "rb") as f:
                audio_bytes = f.read()

            _, ext = os.path.splitext(recording_path)
            # process_audio_bytes is blocking (transcription, diarization, LLM).
            # Run it off the event loop so /api/meeting/jitsi/leave does not freeze the server.
            result = await asyncio.to_thread(
                agent.process_audio_bytes,
                audio_bytes,
                file_extension=ext,
                title=f"Jitsi Meeting ({self._session.session_id if self._session else 'unknown'})",
            )

            if result.ok:
                return {
                    "status": "ok",
                    "minutes": result.minutes.model_dump(),
                    "export": {
                        "docx": result.export.docx_path,
                        "pdf": result.export.pdf_path,
                    },
                    "transcript_preview": result.transcript_text[:500] if result.transcript_text else "",
                }
            else:
                return {"status": "error", "message": result.error}
        except Exception as e:
            logger.error(f"[JitsiBot] Analysis failed: {e}")
            return {"status": "error", "message": str(e)}


# ── Singleton ─────────────────────────────────────────────────────────────────
_bot_instance: Optional[JitsiBot] = None


def get_jitsi_bot() -> JitsiBot:
    """Get or create the global JitsiBot singleton."""
    global _bot_instance
    if _bot_instance is None:
        _bot_instance = JitsiBot()
    return _bot_instance
