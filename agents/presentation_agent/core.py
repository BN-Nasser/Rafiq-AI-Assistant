import os
from pathlib import Path
from typing import Dict, Any

class PresentationCore:
    def parse_user_request(self, text: str) -> Dict[str, Any]:
        text_lower = text.lower()
        
        output_format = "auto"
        if "pptx" in text_lower or "powerpoint" in text_lower:
            output_format = "pptx"
        elif "pdf" in text_lower:
            output_format = "pdf"
        elif "html" in text_lower or "reveal" in text_lower:
            output_format = "html"

        slide_count = 6
        if "short" in text_lower:
            slide_count = 3
        elif "long" in text_lower:
            slide_count = 10

        language = "en"
        if "arabic" in text_lower or "عربي" in text_lower or "بالعربي" in text_lower:
            language = "ar"

        return {
            "topic": text,
            "output_format": output_format,
            "slide_count": slide_count,
            "language": language
        }

    def validate_slides_json(self, data: Dict[str, Any]) -> bool:
        if not isinstance(data, dict):
            return False
        if "title" not in data or "slides" not in data:
            return False
        if not isinstance(data["slides"], list) or len(data["slides"]) == 0:
            return False
        
        for slide in data["slides"]:
            if not isinstance(slide, dict):
                return False
            if "title" not in slide or "content" not in slide or "slide_type" not in slide:
                return False
            if not isinstance(slide["content"], list):
                return False
                
        return True

    def get_output_path(self, filename: str) -> Path:
        """Absolute path under <repo>/outputs/presentations.

        Anchored to the repo, not the process working directory, so the
        download route and the generator always agree on where a deck lives.
        """
        base_dir = Path(__file__).resolve().parents[2] / "outputs" / "presentations"
        base_dir.mkdir(parents=True, exist_ok=True)
        return base_dir / Path(filename).name
