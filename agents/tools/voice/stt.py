import logging
import os

logger = logging.getLogger(__name__)

# Lazy loading for faster-whisper to keep startup fast
def _get_model():
    try:
        from faster_whisper import WhisperModel
        # Use 'base' for a good balance of speed and accuracy
        model = WhisperModel("base", device="cpu", compute_type="int8")
        return model
    except Exception as e:
        logger.error(f"Failed to load Whisper model: {e}")
        return None

def transcribe_audio(audio_path):
    """
    Transcribes an audio file to text using faster-whisper.
    """
    if not os.path.exists(audio_path):
        return f"Error: Audio file {audio_path} not found."
    
    model = _get_model()
    if not model:
        return "Error: Speech-to-Text model unavailable."
    
    try:
        segments, info = model.transcribe(audio_path, beam_size=5)
        text = " ".join([segment.text for segment in segments])
        return text.strip()
    except Exception as e:
        return f"Error during transcription: {str(e)}"
