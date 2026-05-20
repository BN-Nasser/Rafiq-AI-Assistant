from typing import Dict, List

from duckduckgo_search import DDGS


class DuckDuckGoTool:
    def search(self, query: str, max_results: int = 10, timelimit: str = "d") -> List[Dict]:
        results = []
        try:
            with DDGS() as ddgs:
                for r in ddgs.text(
                    query,
                    max_results=max_results,
                    timelimit=timelimit,
                    safesearch="off",
                ):
                    results.append(
                        {
                            "title": r.get("title", ""),
                            "url": r.get("href", ""),
                            "content": r.get("body", ""),
                            "source": self._extract_domain(r.get("href", "")),
                            "score": 0,
                            "image": "",
                        }
                    )
            return results
        except Exception:
            return []

    def search_news(self, query: str, max_results: int = 10) -> List[Dict]:
        results = []
        try:
            with DDGS() as ddgs:
                for r in ddgs.news(
                    query,
                    max_results=max_results,
                    timelimit="d",
                ):
                    results.append(
                        {
                            "title": r.get("title", ""),
                            "url": r.get("url", ""),
                            "content": r.get("body", ""),
                            "source": r.get("source", ""),
                            "image": r.get("image", ""),
                            "date": r.get("date", ""),
                            "score": 0,
                        }
                    )
            return results
        except Exception:
            return []

    def search_multiple(self, queries: List[str], max_per_query: int = 5) -> List[Dict]:
        all_results = []
        seen_urls = set()
        for query in queries:
            results = self.search_news(query, max_per_query)
            if not results:
                results = self.search(query, max_per_query)
            for r in results:
                url = r.get("url", "")
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    all_results.append(r)
        return all_results

    def _extract_domain(self, url: str) -> str:
        try:
            return url.split("//")[-1].split("/")[0].replace("www.", "")
        except Exception:
            return "Unknown"
