from datetime import datetime
import html
import re
from typing import Dict, List
from xml.etree import ElementTree as ET

import requests


class DailyDevTool:
    GRAPHQL_ENDPOINT = "https://app.daily.dev/api/graphql"

    RSS_FEEDS = [
        "https://techcrunch.com/feed/",
        "https://www.theverge.com/rss/index.xml",
        "https://www.wired.com/feed/rss",
        "https://venturebeat.com/feed/",
        "https://thenextweb.com/feed/",
        "https://www.zdnet.com/news/rss.xml",
        "https://arstechnica.com/feed/",
        "https://blog.google/technology/ai/rss/",
        "https://openai.com/news/rss.xml",
        "https://www.anthropic.com/news/rss.xml",
        "https://huggingface.co/blog/feed.xml",
        "https://aws.amazon.com/blogs/machine-learning/feed/",
        "https://engineering.fb.com/feed/",
        "https://netflixtechblog.com/feed",
        "https://www.uber.com/blog/engineering/rss/",
        "https://devblogs.microsoft.com/ai/feed/",
    ]

    STOP_TERMS = {
        "news",
        "today",
        "latest",
        "new",
        "released",
        "update",
        "updates",
        "announcement",
        "paper",
        "research",
        "tools",
        "tool",
        "2026",
        "2025",
    }

    def search_graphql(self, query: str, max_results: int = 10) -> List[Dict]:
        attempts = [
            {
                "query": """
                    query SearchPosts($query: String!, $first: Int!) {
                      searchPosts(query: $query, first: $first) {
                        edges {
                          node {
                            title
                            permalink
                            summary
                            createdAt
                            image
                            source {
                              name
                            }
                          }
                        }
                      }
                    }
                """,
                "variables": {"query": query, "first": max_results},
                "path": ["data", "searchPosts", "edges"],
                "node_key": "node",
            },
            {
                "query": """
                    query Feed($first: Int!) {
                      feed(first: $first) {
                        edges {
                          node {
                            title
                            permalink
                            summary
                            createdAt
                            image
                            source {
                              name
                            }
                          }
                        }
                      }
                    }
                """,
                "variables": {"first": max_results},
                "path": ["data", "feed", "edges"],
                "node_key": "node",
            },
        ]

        for attempt in attempts:
            try:
                response = requests.post(
                    self.GRAPHQL_ENDPOINT,
                    json={"query": attempt["query"], "variables": attempt["variables"]},
                    headers={
                        "Content-Type": "application/json",
                        "User-Agent": "Mozilla/5.0",
                    },
                    timeout=15,
                )
                if response.status_code != 200:
                    continue
                payload = response.json()
                edges = self._dig(payload, attempt["path"])
                if not isinstance(edges, list):
                    continue

                results = []
                for edge in edges:
                    item = edge.get(attempt["node_key"], edge) if isinstance(edge, dict) else {}
                    title = (item.get("title") or "").strip()
                    url = (item.get("permalink") or item.get("url") or "").strip()
                    summary = (item.get("summary") or item.get("description") or "").strip()
                    source_obj = item.get("source") if isinstance(item.get("source"), dict) else {}
                    source_name = (source_obj.get("name") or item.get("source") or "daily.dev").strip()
                    created = (item.get("createdAt") or "").strip()
                    image = (item.get("image") or "").strip()

                    if not title or not url:
                        continue

                    joined = f"{title} {summary}".lower()
                    if query and not self._matches_query(joined, query):
                        continue

                    results.append(
                        {
                            "title": title,
                            "url": url,
                            "content": summary,
                            "source": self._normalize_source(source_name, url),
                            "published_date": self._normalize_date(created),
                            "score": 0.9,
                            "image": image,
                        }
                    )
                    if len(results) >= max_results:
                        break

                if results:
                    return results
            except Exception:
                continue

        return []

    def search_rss_fallback(self, query: str, max_results: int = 10) -> List[Dict]:
        terms = self._query_terms(query)
        results = []
        seen_urls = set()

        for feed_url in self.RSS_FEEDS:
            if len(results) >= max_results:
                break
            try:
                resp = requests.get(
                    feed_url,
                    headers={"User-Agent": "Mozilla/5.0"},
                    timeout=15,
                )
                resp.raise_for_status()
                root = ET.fromstring(resp.text)
                items = root.findall(".//item")
                if not items:
                    items = root.findall(".//{http://www.w3.org/2005/Atom}entry")

                for item in items:
                    title = self._pick_text(item, ["title", "{http://www.w3.org/2005/Atom}title"])
                    link = self._pick_link(item)
                    desc = self._pick_text(
                        item,
                        [
                            "description",
                            "summary",
                            "{http://www.w3.org/2005/Atom}summary",
                            "{http://www.w3.org/2005/Atom}content",
                        ],
                    )
                    pub = self._pick_text(
                        item,
                        [
                            "pubDate",
                            "published",
                            "{http://www.w3.org/2005/Atom}published",
                            "updated",
                            "{http://www.w3.org/2005/Atom}updated",
                        ],
                    )

                    if not title or not link:
                        continue

                    joined = f"{title} {desc}".lower()
                    if terms and not self._matches_terms(joined, terms):
                        continue
                    if link in seen_urls:
                        continue

                    seen_urls.add(link)
                    results.append(
                        {
                            "title": title.strip(),
                            "url": link.strip(),
                            "content": self._clean_html(desc),
                            "source": self._extract_domain(link),
                            "published_date": self._normalize_date(pub),
                            "score": 0.7,
                            "image": "",
                        }
                    )
                    if len(results) >= max_results:
                        break
            except Exception:
                continue

        return results

    def search(self, queries: List[str], max_per_query: int = 5) -> Dict:
        all_results = []
        seen_urls = set()

        for query in queries:
            primary = self.search_graphql(query, max_per_query)
            mode = "graphql"
            if not primary:
                primary = self.search_rss_fallback(query, max_per_query)
                mode = "rss_fallback"

            for item in primary:
                url = item.get("url", "")
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    all_results.append(item)

        return {"results": all_results, "mode": mode if all_results else "none"}

    def _dig(self, payload: Dict, path: List[str]):
        cur = payload
        for key in path:
            if not isinstance(cur, dict):
                return None
            cur = cur.get(key)
        return cur

    def _matches_query(self, text: str, query: str) -> bool:
        terms = self._query_terms(query)
        if not terms:
            return True
        return self._matches_terms(text, terms)

    def _query_terms(self, query: str) -> List[str]:
        raw = [t.strip() for t in re.split(r"\s+", query.lower().strip()) if t.strip()]
        terms = []
        for t in raw:
            if len(t) < 3:
                continue
            if t in self.STOP_TERMS:
                continue
            terms.append(t)
        return terms

    def _matches_terms(self, text: str, terms: List[str]) -> bool:
        hits = sum(1 for t in terms if t in text)
        if not terms:
            return True
        if len(terms) >= 3:
            return hits >= 2
        return hits >= 1

    def _pick_text(self, item, candidates: List[str]) -> str:
        for key in candidates:
            el = item.find(key)
            if el is not None and el.text:
                return el.text.strip()
        return ""

    def _pick_link(self, item) -> str:
        link_el = item.find("link")
        if link_el is not None:
            href = link_el.get("href")
            if href:
                return href
            if link_el.text:
                return link_el.text.strip()

        atom_link = item.find("{http://www.w3.org/2005/Atom}link")
        if atom_link is not None:
            href = atom_link.get("href")
            if href:
                return href
        return ""

    def _clean_html(self, text: str) -> str:
        if not text:
            return ""
        clean = re.sub(r"<[^>]+>", " ", html.unescape(text))
        clean = re.sub(r"\s+", " ", clean).strip()
        return clean[:420]

    def _normalize_date(self, value: str) -> str:
        if not value:
            return datetime.now().strftime("%Y-%m-%d")
        return value

    def _normalize_source(self, source: str, url: str) -> str:
        if source and "." in source:
            return source.lower().replace("www.", "")
        return self._extract_domain(url)

    def _extract_domain(self, url: str) -> str:
        try:
            return url.split("//")[-1].split("/")[0].replace("www.", "").lower()
        except Exception:
            return "daily.dev"