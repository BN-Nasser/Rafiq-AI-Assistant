"""
AudioTool — Unified audio transcription tool.
Uses the centralized STT engine from agents.tools.voice.stt
so all audio processing benefits from the same upgraded Whisper model.
"""
import logging

logger = logging.getLogger(__name__)


class AudioTool:
    def __init__(self):
        self._model = None

    def _get_model(self):
        if self._model is None:
            from agents.tools.voice.stt import _get_model
            self._model = _get_model()
        return self._model

    def extract(self, file_path: str) -> str:
        """Transcribe an audio file to text using the shared Whisper model."""
        model = self._get_model()
        if not model:
            logger.error("AudioTool: Whisper model unavailable")
            return ""
        try:
            segments, info = model.transcribe(file_path, beam_size=5)
            text = " ".join([seg.text.strip() for seg in segments if seg.text]).strip()
            logger.info(
                f"AudioTool: Transcribed audio -> lang={info.language} "
                f"prob={info.language_probability:.2f} len={len(text)}"
            )
            return text
        except Exception as e:
            logger.error(f"AudioTool: Transcription failed: {e}")
            return ""
