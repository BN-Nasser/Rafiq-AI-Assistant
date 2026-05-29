"""
stt.py — Speech-to-Text Engine (Centralized)
Uses faster-whisper with the 'small' model for high-quality Arabic transcription.
All audio tools in Rafiq share this engine via _get_model().
"""
import logging
import os

logger = logging.getLogger(__name__)

# Singleton model instance to avoid reloading on every call
_whisper_model = None

def _get_model():
    """Lazy-load the best suited Whisper model based on current system hardware."""
    global _whisper_model
    if _whisper_model is not None:
        return _whisper_model
    
    from faster_whisper import WhisperModel
    
    # 1. Try Premium/Balanced Whisper on CUDA (GPU)
    # We try 'medium' first. If VRAM is too tight, we catch the error and try 'small'.
    for model_name in ["medium", "small"]:
        try:
            logger.info(f"[STT] Attempting to load Whisper '{model_name}' on CUDA (GPU)...")
            _whisper_model = WhisperModel(model_name, device="cuda", compute_type="float16")
            logger.info(f"[STT] Whisper '{model_name}' model loaded successfully on CUDA (GPU).")
            return _whisper_model
        except Exception as gpu_err:
            logger.warning(f"[STT] CUDA loading for '{model_name}' failed: {gpu_err}.")
            
    # 2. CPU Fallback
    # On CPU, 'medium' is too slow. Use 'small' as high-CPU fallback, then 'base'.
    for model_name in ["small", "base"]:
        try:
            logger.info(f"[STT] GPU unavailable or failed. Loading balanced CPU Whisper '{model_name}'...")
            _whisper_model = WhisperModel(model_name, device="cpu", compute_type="int8")
            logger.info(f"[STT] Whisper '{model_name}' model loaded successfully on CPU.")
            return _whisper_model
        except Exception as cpu_err:
            logger.warning(f"[STT] CPU loading for '{model_name}' failed: {cpu_err}")
            
    # 3. Absolute Fallback
    try:
        logger.warning("[STT] All loads failed. Trying absolute fallback: 'tiny' on CPU...")
        _whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8")
        return _whisper_model
    except Exception as fe:
        logger.critical(f"[STT] Absolute Whisper fallback failed: {fe}")
        return None


def transcribe_audio(audio_path, language="ar"):
    """
    Transcribes an audio file to text using faster-whisper.
    Defaults to Arabic for best accuracy with Egyptian dialect.
    """
    if not os.path.exists(audio_path):
        return f"Error: Audio file {audio_path} not found."

    model = _get_model()
    if not model:
        return "Error: Speech-to-Text model unavailable."

    try:
        segments, info = model.transcribe(
            audio_path,
            beam_size=5,
            language=language,
            vad_filter=True,
            vad_parameters=dict(
                min_silence_duration_ms=300,
                speech_pad_ms=200,
                threshold=0.4,
            ),
        )
        raw_text = " ".join([segment.text.strip() for segment in segments if segment.text]).strip()
        logger.info(f"[STT] Raw Whisper: lang={info.language} prob={info.language_probability:.2f} text='{raw_text[:80]}'")
        
        if not raw_text:
            return ""
        
        # Post-process: correct Arabic using Gemini
        corrected = _correct_arabic(raw_text)
        if corrected and corrected != raw_text:
            logger.info(f"[STT] Corrected: '{corrected[:80]}'")
        return corrected or raw_text
    except Exception as e:
        logger.error(f"[STT] Transcription error: {e}")
        return f"Error during transcription: {str(e)}"


def _correct_arabic(raw_text: str) -> str:
    """
    Uses Gemini to correct garbled Arabic from Whisper.
    Falls back to raw text if Gemini is unavailable.
    """
    if not raw_text or len(raw_text) < 3:
        return raw_text
    try:
        from utils.model_router import get_model_router
        router = get_model_router()
        llm = router.get_llm_for_task("chat")
        
        prompt = (
            "أنت مصحح لغوي. النص التالي ناتج عن تحويل صوت عربي (لهجة مصرية) إلى نص، "
            "وقد يحتوي على أخطاء إملائية أو كلمات مشوّهة. "
            "صحّح النص واكتب الجملة الصحيحة فقط بدون أي شرح أو إضافات.\n\n"
            f"النص: {raw_text}\n"
            "التصحيح:"
        )
        
        result = llm.invoke(prompt)
        
        # Handle various return types from different LLM providers
        if hasattr(result, 'content'):
            content = result.content
        else:
            content = result
        
        if isinstance(content, list):
            # Gemini sometimes returns list of dicts with 'text' keys
            parts = []
            for item in content:
                if isinstance(item, dict):
                    parts.append(item.get('text', '') or item.get('content', ''))
                else:
                    parts.append(str(item))
            corrected = " ".join(parts).strip()
        elif isinstance(content, dict):
            corrected = (content.get('text', '') or content.get('content', '') or str(content)).strip()
        else:
            corrected = str(content or '').strip()
        
        # Sanity: if correction is way too different or empty, keep raw
        if not corrected or len(corrected) < 2:
            return raw_text
        
        # Strip common LLM prefixes that leak into the output
        for prefix in ["التصحيح:", "التصحيح :", "الجملة الصحيحة:", "النص المصحح:"]:
            if corrected.startswith(prefix):
                corrected = corrected[len(prefix):].strip()
        
        return corrected
    except Exception as e:
        logger.warning(f"[STT] Correction failed (using raw): {e}")
        return raw_text
