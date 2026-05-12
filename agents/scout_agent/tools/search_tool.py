from datetime import datetime
import html
import re
from typing import Dict, List
from urllib.parse import parse_qs, quote_plus, unquote, urlparse
from xml.etree import ElementTree as ET

import requests
from agents.scout_agent.tools.duckduckgo_tool import DuckDuckGoTool

try:
    from tavily import TavilyClient
except Exception:
    TavilyClient = None

from config.settings import TAVILY_API_KEY


DEFAULT_TRUSTED_SOURCES = [
    "techcrunch.com",
    "wired.com",
    "theverge.com",
    "reuters.com",
    "bloomberg.com",
    "arxiv.org",
    "nature.com",
    "medium.com",
    "venturebeat.com",
    "thenextweb.com",
    "zdnet.com",
    "arstechnica.com",
    "mit.edu",
    "stanford.edu",
    "openai.com",
    "deepmind.com",
    "huggingface.co",
    "github.com",
    "kaggle.com",
    "towardsdatascience.com",
]

DEFAULT_BLOCKED_SOURCES = [
    "reddit.com",
    "quora.com",
    "pinterest.com",
    "facebook.com",
    "twitter.com",
    "instagram.com",
    "tiktok.com",
    "buzzfeed.com",
    "clickbait-news.com",
]


class SearchTool:
    def __init__(self):
        self.ddg = DuckDuckGoTool()
        self.client = TavilyClient(api_key=TAVILY_API_KEY) if TavilyClient and TAVILY_API_KEY else None
        self.trusted_sources = DEFAULT_TRUSTED_SOURCES.copy()
        self.blocked_sources = DEFAULT_BLOCKED_SOURCES.copy()
        self.last_error = ""

    def search(self, query: str, max_results: int = 10, days_back: int = 1) -> List[Dict]:
        ddg_results = self.ddg.search_news(query, max_results)
        if not ddg_results:
            ddg_results = self.ddg.search(query, max_results)
        if ddg_results:
            filtered = self._filter_blocked(ddg_results)
            if filtered:
                return filtered[:max_results]

        return self._fallback_search(query=query, max_results=max_results)

    def search_tavily(self, query: str, max_results: int = 10, days_back: int = 1) -> List[Dict]:
        if self.client is None:
            return []
        try:
            results = self.client.search(
                query=query,
                search_depth="advanced",
                max_results=max_results * 2,
                include_domains=self.trusted_sources if self.trusted_sources else None,
                exclude_domains=self.blocked_sources,
                days=days_back,
            )
            raw = results.get("results", [])
            filtered = self._filter_blocked(raw)
            return filtered[:max_results]
        except Exception as e:
            self.last_error = f"{type(e).__name__}: {e}"
            return []

    def _fallback_search(self, query: str, max_results: int = 10) -> List[Dict]:
        bing_results = self._bing_rss_search(query=query, max_results=max_results, enforce_trusted=True)
        if bing_results:
            return bing_results
        bing_relaxed = self._bing_rss_search(query=query, max_results=max_results, enforce_trusted=False)
        if bing_relaxed:
            return bing_relaxed
        google_results = self._google_rss_search(query=query, max_results=max_results)
        if google_results:
            return google_results
        return []

    def _bing_rss_search(self, query: str, max_results: int = 10, enforce_trusted: bool = True) -> List[Dict]:
        url = f"https://www.bing.com/news/search?q={quote_plus(query)}&format=RSS"
        headers = {"User-Agent": "Mozilla/5.0"}
        try:
            resp = requests.get(url, timeout=20, headers=headers)
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
            raw_items = root.findall("./channel/item")
            results = []
            for item in raw_items:
                title = (item.findtext("title") or "").strip()
                raw_link = (item.findtext("link") or "").strip()
                desc = (item.findtext("description") or "").strip()
                real_link = self._extract_bing_real_link(raw_link)
                clean_desc = re.sub(r"<[^>]+>", " ", html.unescape(desc)).strip()
                if not title or not real_link:
                    continue
                if any(b in real_link for b in self.blocked_sources):
                    continue
                if enforce_trusted and self.trusted_sources and not any(d in real_link for d in self.trusted_sources):
                    continue
                results.append(
                    {
                        "title": title,
                        "url": real_link,
                        "content": self._normalize_summary(title, clean_desc),
                        "image_url": "",
                        "published_date": (item.findtext("pubDate") or datetime.now().strftime("%Y-%m-%d")),
                        "score": 0.65,
                    }
                )
                if len(results) >= max_results:
                    break
            return results
        except Exception as e:
            self.last_error = f"{self.last_error} | bing={type(e).__name__}: {e}".strip(" |")
            return []

    def _google_rss_search(self, query: str, max_results: int = 10) -> List[Dict]:
        url = f"https://news.google.com/rss/search?q={quote_plus(query)}"
        headers = {"User-Agent": "Mozilla/5.0"}
        try:
            resp = requests.get(url, timeout=20, headers=headers)
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
            raw_items = root.findall("./channel/item")
            results = []
            for item in raw_items:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                desc = (item.findtext("description") or "").strip()
                clean_desc = re.sub(r"<[^>]+>", " ", html.unescape(desc)).strip()
                real_link = self._extract_real_link(desc, link)
                image_url = self._extract_image_url(desc)
                if not title or not link:
                    continue
                if any(b in real_link for b in self.blocked_sources):
                    continue
                results.append(
                    {
                        "title": title,
                        "url": real_link,
                        "content": self._normalize_summary(title, clean_desc),
                        "image_url": image_url,
                        "published_date": (item.findtext("pubDate") or datetime.now().strftime("%Y-%m-%d")),
                        "score": 0.5,
                    }
                )
                if len(results) >= max_results:
                    break
            return results
        except Exception as e:
            self.last_error = f"{self.last_error} | google={type(e).__name__}: {e}".strip(" |")
            return []

    def _extract_bing_real_link(self, raw_link: str) -> str:
        try:
            parsed = urlparse(raw_link)
            qs = parse_qs(parsed.query)
            if "url" in qs and qs["url"]:
                return unquote(qs["url"][0])
            return raw_link
        except Exception:
            return raw_link

    def _extract_real_link(self, description_html: str, fallback_url: str) -> str:
        links = re.findall(r'href="([^"]+)"', description_html)
        for candidate in links:
            if "news.google.com" not in candidate:
                return html.unescape(candidate)
        return fallback_url

    def _extract_image_url(self, description_html: str) -> str:
        m = re.search(r'<img[^>]+src="([^"]+)"', description_html)
        if m:
            return html.unescape(m.group(1))
        return ""

    def _normalize_summary(self, title: str, content: str) -> str:
        text = re.sub(r"\s+", " ", content).strip()
        text = text.replace(title, "").strip(" -|:")
        if not text:
            return title
        if len(text) > 420:
            return text[:417].rstrip() + "..."
        return text

    def _filter_blocked(self, results: List[Dict]) -> List[Dict]:
        clean = []
        for r in results:
            url = r.get("url", "")
            blocked = any(b in url for b in self.blocked_sources)
            if not blocked:
                clean.append(r)
        return clean

    def search_multiple(self, queries: List[str], max_per_query: int = 5) -> List[Dict]:
        all_results = []
        seen_urls = set()
        for query in queries:
            results = self.search(query, max_per_query)
            for r in results:
                url = r.get("url", "")
                if url not in seen_urls:
                    seen_urls.add(url)
                    all_results.append(r)
        return all_results

    def add_trusted_source(self, domain: str) -> None:
        if domain not in self.trusted_sources:
            self.trusted_sources.append(domain)
            if domain in self.blocked_sources:
                self.blocked_sources.remove(domain)

    def remove_trusted_source(self, domain: str) -> None:
        if domain in self.trusted_sources:
            self.trusted_sources.remove(domain)

    def add_blocked_source(self, domain: str) -> None:
        if domain not in self.blocked_sources:
            self.blocked_sources.append(domain)
            if domain in self.trusted_sources:
                self.trusted_sources.remove(domain)

    def remove_blocked_source(self, domain: str) -> None:
        if domain in self.blocked_sources:
            self.blocked_sources.remove(domain)

    def get_sources_status(self) -> Dict:
        return {"trusted": self.trusted_sources, "blocked": self.blocked_sources}
