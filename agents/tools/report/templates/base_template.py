from dataclasses import dataclass, field
from typing import List


RAFIQ_COLORS = {
    "primary": "1F3864",
    "secondary": "2E75B6",
    "accent": "00B0F0",
    "dark": "0D1B2A",
    "light": "F2F7FF",
    "success": "00B050",
    "warning": "FFC000",
    "danger": "C00000",
    "text": "2C2C2C",
    "muted": "7F7F7F",
    "white": "FFFFFF",
}


@dataclass
class ReportData:
    title: str
    subtitle: str = ""
    author: str = "Rafiq AI Assistant"
    date: str = ""
    content: str = ""
    stats: dict = field(default_factory=dict)
    news_items: List[dict] = field(default_factory=list)
    sections: List[dict] = field(default_factory=list)
    charts: List[str] = field(default_factory=list)
    trending_topics: List[str] = field(default_factory=list)
    template: str = "executive"
    output_path: str = ""


class BaseTemplate:
    colors = RAFIQ_COLORS

    def hex_to_rgb(self, hex_color: str):
        h = hex_color.lstrip("#")
        return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))

    def build(self, doc, data: ReportData) -> None:
        raise NotImplementedError