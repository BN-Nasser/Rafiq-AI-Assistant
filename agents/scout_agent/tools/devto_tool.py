from typing import Dict, List

import requests


class DevToTool:
    BASE_URL = "https://dev.to/api"

    def _get_article_detail(self, article_id: int) -> Dict:
        try:
            response = requests.get(
                f"{self.BASE_URL}/articles/{article_id}",
                timeout=10,
            )
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
        return {}

    def get_by_tag(self, tag: str, limit: int = 10) -> List[Dict]:
        try:
            clean_tag = tag.lower().replace(" ", "").replace("-", "")
            response = requests.get(
                f"{self.BASE_URL}/articles",
                params={
                    "tag": clean_tag,
                    "per_page": limit,
                    "top": 1,
                },
                timeout=10,
            ).json()
            if not isinstance(response, list):
                return []
            enriched = []
            for a in response:
                if not isinstance(a, dict) or not a.get("url"):
                    continue

                full_content = (a.get("body_markdown") or "").strip()
                cover = a.get("cover_image", "") or ""
                article_id = a.get("id")
                if article_id and (not full_content or len(full_content) < 500):
                    detail = self._get_article_detail(article_id)
                    if detail:
                        full_content = (detail.get("body_markdown") or detail.get("description") or full_content).strip()
                        cover = detail.get("cover_image", "") or cover

                if not full_content:
                    full_content = (a.get("description") or "").strip()

                enriched.append(
                    {
                        "title": a.get("title", ""),
                        "url": a.get("url", ""),
                        "source": "dev.to",
                        "content": full_content,
                        "score": a.get("positive_reactions_count", 0),
                        "image": cover,
                        "date": a.get("published_at", ""),
                    }
                )
            return enriched
        except Exception:
            return []

    def search_by_fields(self, fields: List[str], limit_per: int = 5) -> List[Dict]:
        all_results = []
        seen_urls = set()
        for field in fields:
            results = self.get_by_tag(field, limit_per)
            for r in results:
                url = r.get("url", "")
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    all_results.append(r)
        return all_results
