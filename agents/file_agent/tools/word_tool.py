from docx import Document


class WordTool:
    def extract(self, file_path: str) -> str:
        doc = Document(file_path)
        lines = [paragraph.text for paragraph in doc.paragraphs if paragraph.text.strip()]
        return "\n".join(lines)
