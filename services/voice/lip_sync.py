import numpy as np
from typing import List

class LipSyncEngine:
    """
    Generates mouth animation data (lip-sync) synchronized with TTS audio.
    Provides aperture levels (0.0 to 1.0) based on volume and frequency.
    """
    def generate_visemes(self, audio_buffer: bytes, sample_rate: int = 24000) -> List[float]:
        """
        Converts raw audio bytes into a sequence of mouth aperture levels.
        Used by the frontend mascot to animate in sync with voice.
        """
        # Convert bytes to numpy array
        samples = np.frombuffer(audio_buffer, dtype=np.int16)
        
        # Simple RMS-based aperture calculation
        # In a professional setup, this would use phoneme detection
        window_size = 1024
        apertures = []
        for i in range(0, len(samples), window_size):
            chunk = samples[i:i+window_size]
            if len(chunk) == 0: continue
            rms = np.sqrt(np.mean(chunk**2))
            # Normalize to 0.0 - 1.0
            aperture = min(1.0, rms / 5000.0) 
            apertures.append(float(aperture))
            
        return apertures

lip_sync_engine = LipSyncEngine()
