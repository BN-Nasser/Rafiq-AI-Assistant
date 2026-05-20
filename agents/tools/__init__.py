# agents/tools/__init__.py

try:
    from agents.tools.notion.notion_tool import NotionTool
except ImportError:
    NotionTool = None

try:
    from agents.tools.voice.stt import transcribe_audio as transcribe
    from agents.tools.voice.tts import text_to_speech as synthesize
except ImportError:
    transcribe = None
    synthesize = None

try:
    from agents.tools.web_search.web_search_tool import WebSearch
except ImportError:
    WebSearch = None

__all__ = [
    "NotionTool",
    "transcribe",
    "synthesize",
    "WebSearch"
]
