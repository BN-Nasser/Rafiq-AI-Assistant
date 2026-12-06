import os
import subprocess

from faster_whisper import WhisperModel


class VideoTool:
    def __init__(self):
        self.model = WhisperModel("base")

    def extract(self, file_path: str) -> str:
        audio_path = file_path.replace(os.path.splitext(file_path)[1], ".wav")
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-i",
                    file_path,
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    "-y",
                    audio_path,
                ],
                capture_output=True,
                timeout=180,
            )
        except subprocess.TimeoutExpired:
            return ""
        segments, _ = self.model.transcribe(audio_path)
        os.remove(audio_path)
        return " ".join([s.text for s in segments])
