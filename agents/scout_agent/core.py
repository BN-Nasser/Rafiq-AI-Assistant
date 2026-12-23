from datetime import datetime
from email.utils import parsedate_to_datetime
import re
import logging
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

from agents.scout_agent.tools.filter_tool import FilterTool
from agents.scout_agent.tools.scheduler_tool import SchedulerTool
from agents.scout_agent.tools.search_tool import SearchTool
from agents.scout_agent.tools.source_manager_tool import SourceManagerTool
from agents.scout_agent.tools.dailydev_tool import DailyDevTool
from agents.scout_agent.tools.devto_tool import DevToTool
from agents.scout_agent.tools.hackernews_tool import HackerNewsTool
from agents.scout_agent.tools.summarizer_tool import SummarizerTool
from agents.tools.report.report_tool import ReportTool
from utils.parsing import safe_float

logger = logging.getLogger(__name__)

class ScoutCore:
    TOPIC_EXPANSION = {
        "llms": "Large Language Models LLMs",
        "llm": "Large Language Models LLM",
        "ai agents": "AI Agents autonomous agents",
        "ai": "Artificial Intelligence AI",
        "ml": "Machine Learning ML",
        "mlops": "MLOps Machine Learning Operations",
        "nlp": "Natural Language Processing NLP",
        "cv": "Computer Vision CV",
        "rl": "Reinforcement Learning RL",
        "genai": "Generative AI GenAI",
        "data science": "Data Science analytics",
        "cloud native": "Cloud Native Kubernetes",
        "web development": "Web Development frontend backend",
        "cybersecurity": "Cybersecurity security infosec",
        "blockchain": "Blockchain Web3 crypto",
        "robotics": "Robotics autonomous robots",
        "gen ai": "Generative AI GenAI",
    }

    def __init__(self):
        self.search_tool = SearchTool()
        self.source_manager_tool = SourceManagerTool()
        self.filter_tool = FilterTool()
        self.scheduler_tool = SchedulerTool()
        self.report_agent = ReportTool()
        self.dailydev_tool = DailyDevTool()
        self.devto_tool = DevToTool()
        self.hn_tool = HackerNewsTool()
        self.summarizer_tool = SummarizerTool()

    def expand_topic(self, topic: str) -> str:
        """Expand short topic names to better search queries."""
        key = topic.lower().strip()
        return self.TOPIC_EXPANSION.get(key, topic)

    def parse_article_datetime(self, value: str):
        if not value:
            return None
        raw = value.strip()
        raw = re.sub(r"\bCairo\b", "+0200", raw, flags=re.IGNORECASE)
        formats = [
            "%Y-%m-%dT%H:%M:%S.%fZ",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
            "%a, %d %b %Y %H:%M %z",
            "%a, %d %b %Y %H:%M:%S %Z",
            "%a, %d %b %Y %H:%M:%S %z",
            "%a, %d %b %Y %H:%M %Z",
        ]
        for fmt in formats:
            try:
                dt = datetime.strptime(raw, fmt)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=ZoneInfo("UTC"))
                return dt.astimezone(ZoneInfo("Africa/Cairo"))
            except Exception:
                continue
        try:
            dt = parsedate_to_datetime(raw)
            if dt is not None:
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=ZoneInfo("UTC"))
                return dt.astimezone(ZoneInfo("Africa/Cairo"))
        except Exception:
            pass
        m = re.search(
            r"([A-Za-z]{3},\s*\d{1,2}\s+[A-Za-z]{3}\s+\d{4}\s+\d{1,2}:\d{2}(?::\d{2})?\s*[+-]\d{4})",
            raw,
        )
        if m:
            for fmt in ["%a, %d %b %Y %H:%M %z", "%a, %d %b %Y %H:%M:%S %z"]:
                try:
                    dt = datetime.strptime(m.group(1), fmt)
                    return dt.astimezone(ZoneInfo("Africa/Cairo"))
                except Exception:
                    continue
        return None

    def search_topic(self, topic: str, max_results: int) -> List[Dict]:
        collected = []
        seen_urls = set()
        # Which sources did not answer. scout_now clears this before it starts
        # and reports it instead of calling an empty result a success.
        if not hasattr(self, "source_failures"):
            self.source_failures = []

        def add_results(raw_results: List[Dict], source_name: str):
            added = 0
            for r in raw_results:
                if len(collected) >= max_results * 2:
                    break
                url = r.get("url", "")
                if not url or url in seen_urls:
                    continue
                seen_urls.add(url)
                collected.append(self.normalize_article(r, topic, source_name))
                added += 1
            logger.info(f"[Scout] {source_name}: +{added} articles for '{topic}' (total: {len(collected)})")

        if len(collected) < max_results:
            try:
                res = self.dailydev_tool.search([topic], max_per_query=max_results)
                add_results(res.get("results", []), "DailyDev")
            except Exception as e:
                self.source_failures.append("DailyDev")
                logger.warning("DailyDev search failed (error category: %s)", type(e).__name__)

        if len(collected) < max_results:
            try:
                clean_tag = topic.lower().replace(" ", "").replace("-", "")
                res = self.devto_tool.get_by_tag(clean_tag, limit=max_results)
                add_results(res, "DevTo")
            except Exception as e:
                self.source_failures.append("DevTo")
                logger.warning("DevTo search failed (error category: %s)", type(e).__name__)

        if len(collected) < max_results:
            try:
                res = self.hn_tool.search_by_keyword(topic, limit=max_results)
                add_results(res, "HackerNews")
            except Exception as e:
                self.source_failures.append("HackerNews")
                logger.warning("HackerNews search failed (error category: %s)", type(e).__name__)

        # DuckDuckGo as fallback
        try:
            from agents.scout_agent.tools.duckduckgo_tool import DuckDuckGoTool
            ddg = DuckDuckGoTool()
            if len(collected) < max_results:
                res = ddg.search_news(topic, max_results=max_results)
                add_results(res, "DuckDuckGo-News")
            if len(collected) < max_results:
                res = ddg.search(topic, max_results=max_results, timelimit="w")
                add_results(res, "DuckDuckGo-Text")
        except Exception as e:
            self.source_failures.append("DuckDuckGo")
            logger.warning("DuckDuckGo search failed (error category: %s)", type(e).__name__)

        return collected[:max_results]

    def normalize_article(self, r: Dict, topic: str, source_name: str) -> Dict:
        url = r.get("url", "")
        raw_image = (
            r.get("image") or r.get("image_url")
            or r.get("cover_image") or r.get("thumbnail") or r.get("urlToImage") or ""
        )
        return {
            "title": (r.get("title") or "Untitled").strip(),
            "source": (r.get("source") or self._extract_domain(url) or source_name),
            "url": url,
            "summary": (r.get("content") or r.get("body") or r.get("description") or r.get("summary") or "")[:1000],
            "published_at": (r.get("published_date") or r.get("date") or r.get("created_at") or "Recently"),
            "relevance_score": safe_float(r.get("score") or r.get("relevance", 0) or 0.7, 0.7),
            "category": "News",
            "topic": topic,
            "image": raw_image if self._is_valid_image(raw_image) else "",
            "source_tool": source_name
        }

    def _is_valid_image(self, url: str) -> bool:
        if not url or not url.startswith("http"):
            return False
        skip_patterns = ["1x1", "pixel", "tracking", "analytics", "logo", "avatar", "icon", "favicon"]
        url_lower = url.lower()
        if any(p in url_lower for p in skip_patterns):
            return False
        valid_exts = [".jpg", ".jpeg", ".png", ".webp", ".gif"]
        valid_cdns = ["images.", "img.", "cdn.", "media.", "static.", "assets.", "content."]
        return any(ext in url_lower for ext in valid_exts) or any(cdn in url_lower for cdn in valid_cdns)

    def _extract_domain(self, url: str) -> str:
        try:
            return url.split("//")[-1].split("/")[0].replace("www.", "")
        except Exception:
            return "Source"

    def enrich_articles(self, articles: List[Dict], max_to_enrich: int = 5) -> List[Dict]:
        enriched_count = 0
        for i, article in enumerate(articles):
            if len(article.get("summary", "")) > 300:
                continue
            if enriched_count >= max_to_enrich:
                break
            url = article.get("url", "")
            if not url or any(d in url for d in ["github.com", "youtube.com", "twitter.com", "reddit.com"]):
                continue
            try:
                import signal
                def handler(s, f): raise TimeoutError()
                signal.signal(signal.SIGALRM, handler)
                signal.alarm(10)
                result = self.summarizer_tool.summarize_url(url)
                signal.alarm(0)
                if result.get("success") and result.get("summary"):
                    articles[i]["summary"] = result["summary"]
                    articles[i]["scraped"] = True
                    enriched_count += 1
            except Exception:
                signal.alarm(0)
                continue
        return articles

    def generate_report(self, topics: List[str], articles: List[Dict]) -> Dict:
        report_title = f"Intelligence Brief: {datetime.now().strftime('%B %d, %Y')}"
        report_content = ""
        for topic in topics:
            topic_articles = [a for a in articles if a.get("topic") == topic]
            if topic_articles:
                report_content += f"\n## {topic}\n"
                for a in topic_articles:
                    report_content += f"### {a['title']}\nSource: {a['source']} | Date: {a['published_at']}\n{a['summary']}\n\n"
        
        # Use NewsTemplate (more professional, with stats and topic index)
        return self.report_agent.generate_news_report(
            news=articles,
            title=report_title,
            trending_topics=topics
        )

    def scout_now(self, topic: str, max_results: int = 10) -> Dict:
        """Entry point for BriefingCore to get latest news for a set of topics."""
        all_articles = []
        # If topic is comma separated, split and search each
        topics = [t.strip() for t in topic.split(",")] if "," in topic else [topic]
        self.source_failures = []

        for t in topics:
            expanded = self.expand_topic(t)
            results = self.search_topic(expanded, max_results=max_results // len(topics) + 1)
            all_articles.extend(results)
            
        # Deduplicate and sort by relevance
        seen = set()
        unique = []
        for a in all_articles:
            if a['url'] not in seen:
                unique.append(a)
                seen.add(a['url'])
                
        # Optional: Enrich top results
        unique = self.enrich_articles(unique[:max_results])

        # An empty list is not a quiet day if the sources were down: say which
        # ones did not answer so the briefing can tell the user.
        failed = sorted(set(getattr(self, "source_failures", [])))
        if not unique:
            status = "no_articles"
        elif failed:
            status = "partial"
        else:
            status = "success"

        return {
            "articles": unique,
            "topics": topics,
            "status": status,
            "sources_failed": failed,
        }
