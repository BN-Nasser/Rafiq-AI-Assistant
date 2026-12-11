import edge_tts
import asyncio
import os
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Voice profile configurations
VOICE_PROFILES = {
    # ── Egyptian Arabic (Edge-TTS, free, no keys) ──
    "edge_male":      {"engine": "edge_tts", "voice": "ar-EG-ShakirNeural", "lang": "ar"},
    "edge_female":    {"engine": "edge_tts", "voice": "ar-EG-SalmaNeural",  "lang": "ar"},

    # ── English (Edge-TTS, free, no keys) ──
    "edge_en_male":   {"engine": "edge_tts", "voice": "en-US-GuyNeural",    "lang": "en"},
    "edge_en_female": {"engine": "edge_tts", "voice": "en-US-JennyNeural",  "lang": "en"},

    # ── Supertonic profiles (On-device, fastest, 44.1kHz quality) ──
    "supertonic_male":   {"engine": "supertonic", "voice": "M1", "lang": "ar"},
    "supertonic_female": {"engine": "supertonic", "voice": "F1", "lang": "ar"},
    "supertonic_en":     {"engine": "supertonic", "voice": "M3", "lang": "en"},

    # ── Premium OpenAI profiles (requires OPENAI_API_KEY) ──
    "openai_premium": {"engine": "openai", "voice": "onyx",    "model": "tts-1-hd"},
    "openai_female":  {"engine": "openai", "voice": "shimmer", "model": "tts-1"},

    # ── Premium ElevenLabs profiles (requires ELEVEN_API_KEY) ──
    "eleven_premium": {"engine": "elevenlabs", "voice_id": "pNInz6obpgq5mWzIA5jC"}
}

# ── Supertonic Singleton ──────────────────────────────────────────────────────
_supertonic_tts = None
_supertonic_available = None

def _get_supertonic():
    """Lazy-load Supertonic TTS singleton (99M params, loaded once)."""
    global _supertonic_tts, _supertonic_available
    if _supertonic_available is False:
        return None
    if _supertonic_tts is not None:
        return _supertonic_tts
    try:
        from supertonic import TTS
        _supertonic_tts = TTS(auto_download=True)
        _supertonic_available = True
        logger.info("[TTS] Supertonic loaded (99M params, 44.1kHz, on-device)")
        return _supertonic_tts
    except ImportError:
        _supertonic_available = False
        logger.info("[TTS] Supertonic not installed — using Edge-TTS fallback")
        return None
    except Exception as e:
        _supertonic_available = False
        logger.warning(f"[TTS] Supertonic init failed: {e} — using Edge-TTS fallback")
        return None


async def _edge_tts_synthesize(text: str, output_path: str, profile: dict, lang: str = "ar") -> Optional[str]:
    """Dedicated Edge-TTS synthesis."""
    try:
        # Use the profile voice if it's an edge_tts profile, otherwise pick a default
        if profile.get("engine") == "edge_tts":
            edge_voice = profile["voice"]
        else:
            edge_voice = "ar-EG-ShakirNeural" if lang == "ar" else "en-US-GuyNeural"

        logger.info(f"[TTS] Edge-TTS synthesizing with voice: {edge_voice}")
        communicate = edge_tts.Communicate(text, edge_voice)
        await communicate.save(output_path)
        logger.info(f"[TTS] Edge-TTS synthesis successful: {output_path}")
        return output_path
    except Exception as e:
        logger.critical(f"[TTS] Edge-TTS failed: {e}")
        return None


def usable_audio(path: Optional[str]) -> Optional[str]:
    """Return path only when a real, non-empty audio file is there.

    Synthesis engines can change the extension (Supertonic writes .wav for a
    requested .mp3), so callers must use the returned path, not the one they
    asked for, and must never announce a voice reply that does not exist.
    """
    if path and os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    return None


async def text_to_speech(text: str, output_path: str, lang: str = "ar", voice_profile: str = "default") -> Optional[str]:
    """
    Converts text to an mp3/wav file using the best available TTS engine with fallbacks.
    Priority: supertonic (on-device) -> openai -> elevenlabs -> edge_tts (guaranteed)
    """
    if not text or not text.strip():
        logger.warning("[TTS] Empty text provided for synthesis.")
        return None

    # Determine execution profile
    profile = VOICE_PROFILES.get(voice_profile)
    is_explicit_edge = voice_profile.startswith("edge_") and profile is not None

    if not profile:
        # Default fallback selectors based on language
        if lang == "en":
            profile = VOICE_PROFILES["supertonic_en"]
        else:
            profile = VOICE_PROFILES["supertonic_male"]

    logger.info(f"[TTS] voice_profile={voice_profile}, engine={profile['engine']}, voice={profile.get('voice','?')}")

    # ── FAST PATH: Edge-TTS profiles go directly to Edge-TTS (skip premium attempts) ──
    if is_explicit_edge:
        return await _edge_tts_synthesize(text, output_path, profile, lang)

    # ── 1. Attempt Supertonic (fastest, on-device, no network) ──
    tts = _get_supertonic()
    if tts and (profile["engine"] == "supertonic" or voice_profile == "default"):
        try:
            logger.info("[TTS] Attempting Supertonic (on-device, 44.1kHz)...")
            voice_name = profile.get("voice", "M1")
            style = tts.get_voice_style(voice_name=voice_name)
            
            # Use "na" for language-agnostic when unsure
            tts_lang = lang if lang in ("ar", "en", "fr", "de", "es", "ja", "ko", "tr", "ru") else "na"
            
            wav, duration = tts.synthesize(
                text=text, lang=tts_lang,
                voice_style=style,
                total_steps=8,  # Quality: 5 (low) to 12 (high)
                speed=1.05,
            )
            
            # Save — Supertonic outputs WAV, convert path if needed
            wav_path = output_path.replace(".mp3", ".wav") if output_path.endswith(".mp3") else output_path
            tts.save_audio(wav, wav_path)
            logger.info(f"[TTS] Supertonic synthesis successful: {wav_path} ({duration[0]:.2f}s)")
            return wav_path
        except Exception as se:
            logger.warning(f"[TTS] Supertonic synthesis failed: {se}. Falling back...")

    # ── 2. Attempt premium OpenAI TTS (only with real OpenAI keys) ──
    openai_key = os.getenv("OPENAI_API_KEY")
    is_real_openai_key = openai_key and openai_key.startswith("sk-")
    if profile["engine"] == "openai" or (voice_profile == "default" and is_real_openai_key):
        try:
            logger.info("[TTS] Attempting premium OpenAI TTS...")
            from openai import AsyncOpenAI
            client = AsyncOpenAI(api_key=openai_key)
            
            voice = profile.get("voice", "onyx")
            model = profile.get("model", "tts-1")
            
            response = await client.audio.speech.create(
                model=model,
                voice=voice,
                input=text
            )
            response.stream_to_file(output_path)
            logger.info(f"[TTS] OpenAI synthesis successful: {output_path}")
            return output_path
        except Exception as oe:
            logger.warning(f"[TTS] OpenAI synthesis failed: {oe}. Falling back...")

    # ── 3. Attempt premium ElevenLabs TTS ──
    eleven_key = os.getenv("ELEVENLABS_API_KEY") or os.getenv("ELEVEN_API_KEY")
    if profile["engine"] == "elevenlabs" or (voice_profile == "default" and eleven_key):
        try:
            logger.info("[TTS] Attempting ElevenLabs premium TTS...")
            import httpx
            voice_id = profile.get("voice_id", "pNInz6obpgq5mWzIA5jC")
            url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
            
            headers = {
                "Accept": "audio/mpeg",
                "Content-Type": "application/json",
                "xi-api-key": eleven_key
            }
            data = {
                "text": text,
                "model_id": "eleven_multilingual_v2",
                "voice_settings": {
                    "stability": 0.5,
                    "similarity_boost": 0.75
                }
            }
            
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, json=data, headers=headers)
                if resp.status_code == 200:
                    with open(output_path, "wb") as f:
                        f.write(resp.content)
                    logger.info(f"[TTS] ElevenLabs synthesis successful: {output_path}")
                    return output_path
                else:
                    raise Exception(f"HTTP {resp.status_code}: {resp.text}")
        except Exception as ele:
            logger.warning(f"[TTS] ElevenLabs synthesis failed: {ele}. Falling back...")

    # ── 4. Edge-TTS Fallback (Guaranteed to work free) ──
    return await _edge_tts_synthesize(text, output_path, profile, lang)


def generate_voice_sync(text: str, output_path: str, lang: str = "ar", voice_profile: str = "default") -> Optional[str]:
    """Synchronous wrapper for text_to_speech."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(text_to_speech(text, output_path, lang, voice_profile))
