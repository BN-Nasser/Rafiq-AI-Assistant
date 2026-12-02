from pathlib import Path
import sys
import fitz
from agents.file_agent.tools.libs.deepdoc.parser import PlainParser

class PDFTool:
    def extract(self, file_path: str) -> str:
        try:
            parser = PlainParser()
            lines, _ = parser(file_path)
            text = "\n".join([item[0] for item in lines if item and item[0]])
            if text.strip():
                return text.strip()
        except Exception:
            pass
        doc = fitz.open(file_path)
        text = "\n".join([page.get_text() for page in doc])
        doc.close()
        return text.strip()
