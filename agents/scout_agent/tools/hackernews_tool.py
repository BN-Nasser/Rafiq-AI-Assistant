from typing import Dict, List

import requests


class HackerNewsTool:
    BASE_URL = "https://hacker-news.firebaseio.com/v0"
    ALGOLIA_URL = "https://hn.algolia.com/api/v1/search"

    def search_by_keyword(self, keyword: str, limit: int = 10) -> List[Dict]:
        try:
            response = requests.get(
                self.ALGOLIA_URL,
                params={
                    "query": keyword,
                    "tags": "story",
                    "hitsPerPage": limit,
                    "numericFilters": "created_at_i>" + str(self._yesterday_timestamp()),
                },
                timeout=10,
            ).json()
            return [
                {
                    "title": h.get("title", ""),
                    "url": h.get("url", ""),
                    "source": "news.ycombinator.com",
                    "content": h.get("title", ""),
                    "score": h.get("points", 0),
                    "image": "",
                    "date": h.get("created_at", ""),
                }
                for h in response.get("hits", [])
                if h.get("url")
            ]
        except Exception:
            return []

    def get_top_stories(self, limit: int = 10) -> List[Dict]:
        try:
            ids = requests.get(
                f"{self.BASE_URL}/topstories.json",
                timeout=10,
            ).json()[: limit * 2]
            stories = []
            for story_id in ids:
                if len(stories) >= limit:
                    break
                item = requests.get(
                    f"{self.BASE_URL}/item/{story_id}.json",
                    timeout=5,
                ).json()
                if item and item.get("url"):
                    stories.append(
                        {
                            "title": item.get("title", ""),
                            "url": item.get("url", ""),
                            "source": "news.ycombinator.com",
                            "content": item.get("title", ""),
                            "score": item.get("score", 0),
                            "image": "",
                            "date": "",
                        }
                    )
            return stories
        except Exception:
            return []

    def _yesterday_timestamp(self) -> int:
        import time

        return int(time.time()) - 86400
