from faster_whisper import WhisperModel


class AudioTool:
    def __init__(self):
        self.model = WhisperModel("base", device="cpu", compute_type="int8")

    def extract(self, file_path: str) -> str:
        segments, _ = self.model.transcribe(file_path)
        return " ".join([segment.text.strip() for segment in segments if segment.text]).strip()