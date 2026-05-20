import os
from anthropic import Anthropic
from typing import Optional

class VoiceCorrection:
    def __init__(self):
        self.client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    async def clean_transcript(self, transcript: str, context: Optional[str] = None) -> str:
        """
        Detects and fixes STT hallucinations or errors (e.g., Whisper mishearing words).
        Uses LLM to verify if the text makes sense in the current context.
        """
        if not transcript or len(transcript) < 5:
            return transcript

        prompt = f"""You are a Voice Transcript Correction specialist.
Original Transcript: "{transcript}"
Context: {context or "General conversation"}

Tasks:
1. Identify phonetically similar but contextually wrong words (hallucinations).
2. Fix punctuation and grammar while maintaining the original tone.
3. If the transcript is pure noise or meaningless, return a brief note.

Return ONLY the corrected transcript.
Corrected:"""

        try:
            response = self.client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=1000,
                messages=[{"role": "user", "content": prompt}]
            )
            return response.content[0].text.strip()
        except Exception:
            return transcript

voice_correction = VoiceCorrection()
