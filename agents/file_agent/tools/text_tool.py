import json
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup


class TextTool:
    def extract(self, file_path: str) -> str:
        ext = Path(file_path).suffix.lower()
        if ext in {".txt", ".md", ".mdx"}:
            return Path(file_path).read_text(encoding="utf-8", errors="ignore").strip()
        if ext == ".html":
            html = Path(file_path).read_text(encoding="utf-8", errors="ignore")
            return BeautifulSoup(html, "html.parser").get_text("\n", strip=True)
        if ext == ".json":
            raw = Path(file_path).read_text(encoding="utf-8", errors="ignore")
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                return raw
            return json.dumps(data, indent=2, ensure_ascii=False)
        if ext == ".csv":
            return pd.read_csv(file_path).to_string(index=False)
        raise ValueError("Unsupported text file type: " + ext)
