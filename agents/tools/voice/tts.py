import edge_tts
import asyncio
import os
import logging

logger = logging.getLogger(__name__)

# Recommended voices
VOICES = {
    "ar": "ar-EG-ShakirNeural", # Arabic (Egypt) - Natural sounding
    "en": "en-US-GuyNeural"     # English (US)
}

async def text_to_speech(text, output_path, lang="ar"):
    """
    Converts text to an mp3 file using edge-tts.
    """
    voice = VOICES.get(lang, VOICES["ar"])
    
    try:
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(output_path)
        return output_path
    except Exception as e:
        logger.error(f"TTS Error: {e}")
        return None

def generate_voice_sync(text, output_path, lang="ar"):
    """Synchronous wrapper for text_to_speech."""
    return asyncio.run(text_to_speech(text, output_path, lang))
