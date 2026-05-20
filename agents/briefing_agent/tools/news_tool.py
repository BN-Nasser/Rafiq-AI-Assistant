"""Tool for fetching latest news using Tavily API."""

from typing import List

from tavily import TavilyClient

from config.settings import TAVILY_API_KEY


class NewsTool:
    """Fetches latest news and search results via Tavily."""

    def __init__(self):
        if not TAVILY_API_KEY:
            raise ValueError("TAVILY_API_KEY is missing in settings.")
        self.client = TavilyClient(api_key=TAVILY_API_KEY)

    def get_news(self, topic: str, max_results: int = 5) -> List[str]:
        """Fetch latest news about a topic."""
        results = self.client.search(query=topic, search_depth="basic", max_results=max_results)
        return [result["content"] for result in results.get("results", [])]