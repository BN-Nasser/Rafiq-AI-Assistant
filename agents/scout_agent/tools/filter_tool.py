import re
from typing import Dict, List
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from scrapling import Fetcher
from agents.scout_agent.tools.summarizer_tool import SummarizerTool

try:
    import trafilatura
except Exception:
    trafilatura = None


IMPORTANCE_KEYWORDS = {
    "high": [
        "breaking",
        "major",
        "critical",
        "urgent",
        "revolutionary",
        "breakthrough",
        "announced",
        "launches",
        "released",
        "new",
        "first",
        "biggest",
        "largest",
        "significant",
    ],
    "medium": [
        "update",
        "improves",
        "expands",
        "grows",
        "reports",
        "study",
        "research",
        "analysis",
        "trend",
        "popular",
        "rising",
        "increasing",
    ],
    "low": [
        "opinion",
        "review",
        "guide",
        "tutorial",
        "tips",
        "tricks",
        "how to",
        "introduction",
        "basics",
        "beginner",
    ],
}


class FilterTool:
    def __init__(self):
        self.fetcher = None
        self.summarizer = SummarizerTool()
        try:
            self.fetcher = Fetcher.configure(auto_match=False)
        except Exception:
            self.fetcher = None

    def score_importance(self, article: Dict) -> str:
        text = (article.get("title", "") + " " + article.get("content", "")).lower()

        high_keywords = [
            "breaking",
            "just announced",
            "launches",
            "released",
            "major update",
            "revolutionary",
            "breakthrough",
            "first ever",
            "officially",
            "new model",
            "gpt",
            "claude",
            "gemini",
            "raises",
            "billion",
            "acquired",
        ]

        medium_keywords = [
            "update",
            "improves",
            "study",
            "research",
            "trend",
            "growing",
            "report",
            "analysis",
            "explains",
            "introduces",
            "expands",
        ]

        high_score = sum(1 for k in high_keywords if k in text)
        medium_score = sum(1 for k in medium_keywords if k in text)

        if high_score >= 2:
            return "high"
        elif high_score == 1 or medium_score >= 2:
            return "medium"
        else:
            return "low"

    def format_article(self, raw: Dict, field: str) -> Dict:
        url = raw.get("url", "")
        domain = self._extract_domain(url)
        full_article = (raw.get("content", "") or "").strip()
        if not full_article:
            full_article = raw.get("title", "")
        title = raw.get("title", "No title")
        keywords = []
        image_url = raw.get("image_url", "") or raw.get("image", "") or raw.get("thumbnail", "") or raw.get("urlToImage", "")
        if url:
            enhanced = self._extract_page_metadata(url)
            if enhanced.get("summary") and len(enhanced.get("summary", "")) > len(full_article):
                full_article = enhanced["summary"]
            if not image_url and enhanced.get("image_url"):
                image_url = enhanced["image_url"]

        if url:
            parsed = self.summarizer.summarize_url(url, sentences=4)
            if parsed.get("success"):
                if parsed.get("full_text") and len(parsed.get("full_text", "")) > len(full_article):
                    full_article = parsed.get("full_text", "")
                if parsed.get("title"):
                    title = parsed.get("title")
                keywords = parsed.get("keywords", [])
                summary_raw = parsed.get("summary", "")
            else:
                summary_raw = self.summarizer.summarize_text(full_article, sentences=4, method="auto")
                keywords = self.summarizer.extract_keywords(full_article, n=8)
        else:
            summary_raw = self.summarizer.summarize_text(full_article, sentences=4, method="auto")
            keywords = self.summarizer.extract_keywords(full_article, n=8)

        if image_url and self._looks_like_bad_image(image_url):
            image_url = ""

        summary_text = self._format_summary_block(summary_raw)

        takeaways = self.summarizer.extract_key_sentences(full_article, n=3)
        if not takeaways:
            takeaways = self._build_key_takeaways_fallback(summary_raw or full_article)
        takeaways = self._sanitize_takeaways(takeaways)
        article_excerpt = self._build_article_excerpt(full_article)
        if not article_excerpt:
            article_excerpt = self._build_article_excerpt(summary_raw or raw.get("content", "") or title)

        relevance_text = self._clean_text(full_article)
        if not relevance_text:
            relevance_text = summary_text

        return {
            "title": title,
            "source": domain,
            "url": url,
            "date": raw.get("published_date") or raw.get("date") or "Today",
            "article_excerpt": article_excerpt,
            "summary": summary_text[:12000],
            "takeaways": takeaways,
            "keywords": keywords,
            "importance": self.score_importance(raw),
            "field": field,
            "score": raw.get("score", 0),
            "image_url": image_url,
            "relevance": self._relevance_score(raw.get("title", ""), relevance_text, field),
        }

    def _format_summary_block(self, summary_text: str) -> str:
        cleaned = self._clean_text(summary_text)
        if not cleaned:
            return "No summary available."
        sentences = self._split_sentences(cleaned)
        if not sentences:
            one = self._normalize_summary_output(cleaned, max_words=40)
            return f"Summary\n- {one}" if one else "No summary available."
        bullets = []
        for sentence in sentences[:4]:
            bullet = self._normalize_summary_output(sentence, max_words=36)
            if bullet:
                bullets.append(bullet)
        if not bullets:
            return "No summary available."
        out = ["Summary"]
        out.extend([f"- {b}" for b in bullets])
        return "\n".join(out)

    def _build_article_excerpt(self, text: str, max_lines: int = 5) -> str:
        cleaned = self._clean_text(text)
        if not cleaned:
            return ""

        sentences = self._split_sentences(cleaned)
        if not sentences:
            one = self._normalize_summary_output(cleaned, max_words=36)
            return f"- {one}" if one else ""

        lines = []
        for sentence in sentences[:max_lines]:
            line = self._normalize_summary_output(sentence, max_words=34)
            if line:
                lines.append(f"- {line}")
        return "\n".join(lines)

    def _build_key_takeaways_fallback(self, text: str) -> List[str]:
        cleaned = self._clean_text(text)
        if not cleaned:
            return []
        sentences = self._split_sentences(cleaned)
        if not sentences:
            one = self._normalize_summary_output(cleaned, max_words=26)
            return [one] if one else []
        picks = []
        for sentence in sentences[:3]:
            bullet = self._normalize_summary_output(sentence, max_words=26)
            if bullet:
                picks.append(bullet)
        return picks[:3]

    def _sanitize_takeaways(self, items: List[str]) -> List[str]:
        cleaned_items = []
        seen = set()
        for item in items or []:
            s = self._clean_text(item or "")
            if not s:
                continue

            s = re.sub(r"^(summary|key\s*takeaways?)\s*[:\-]\s*", "", s, flags=re.I)
            s = re.sub(r"^[\-•\*]+\s*", "", s)
            s = re.sub(r"\s+", " ", s).strip(" -:\t")
            if not s:
                continue

            s = self._normalize_summary_output(s, max_words=30)
            key = s.lower()
            if key in seen:
                continue
            seen.add(key)
            cleaned_items.append(s)
            if len(cleaned_items) >= 3:
                break
        return cleaned_items

    def _needs_enrichment(self, title: str, summary: str) -> bool:
        t = (title or "").strip().lower()
        s = (summary or "").strip().lower()
        if len(s) < 1200:
            return True
        if s == t:
            return True
        if s.replace("-", " ").replace("|", " ").strip() == t.replace("-", " ").replace("|", " ").strip():
            return True
        if s.endswith("..."):
            return True
        return False

    def _summarize_extractive(self, text: str, title: str, field: str, max_sentences: int = 3) -> str:
        cleaned = self._clean_text(text)
        if not cleaned:
            return "No summary available."

        sentences = self._split_sentences(cleaned)
        if len(sentences) <= 2:
            return self._normalize_summary_output(cleaned, max_words=120)

        title_terms = self._important_terms(f"{title} {field}")
        sentence_scores = []
        for idx, sentence in enumerate(sentences):
            score = self._score_sentence(sentence, title_terms, idx)
            sentence_scores.append((score, idx, sentence))

        sentence_scores.sort(key=lambda item: (item[0], -item[1]), reverse=True)
        chosen = []
        seen_idx = set()
        for _, idx, sentence in sentence_scores:
            if idx in seen_idx:
                continue
            chosen.append((idx, sentence))
            seen_idx.add(idx)
            if len(chosen) >= max_sentences:
                break

        chosen.sort(key=lambda item: item[0])
        bullets = [self._normalize_summary_output(sentence, max_words=42) for _, sentence in chosen]
        bullets = [b for b in bullets if b]
        if not bullets:
            return self._normalize_summary_output(cleaned, max_words=120)

        output = ["Summary"]
        output.extend(f"- {bullet}" for bullet in bullets)
        return "\n".join(output)

    def _clean_text(self, text: str) -> str:
        if not text:
            return ""
        out = text
        out = re.sub(r"```.*?```", " ", out, flags=re.S)
        out = re.sub(r"!\[[^\]]*\]\([^\)]+\)", " ", out)
        out = re.sub(r"\[(.*?)\]\((https?://[^\)]+)\)", r"\1", out)
        out = re.sub(r"\s+", " ", out)
        return out.strip()

    def _split_sentences(self, text: str) -> List[str]:
        parts = re.split(r"(?<=[.!?])\s+", text)
        cleaned = []
        for part in parts:
            s = part.strip()
            if len(s) < 20:
                continue
            cleaned.append(s)
        return cleaned

    def _important_terms(self, text: str) -> List[str]:
        tokens = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9_\-\.]{2,}", text.lower())
        stop = {
            "the", "and", "for", "with", "from", "that", "this", "have", "will", "are", "was", "were",
            "into", "over", "than", "then", "also", "more", "less", "very", "just", "today", "news",
            "update", "updates", "latest", "new", "what", "why", "how", "when", "where", "who", "because",
            "about", "their", "them", "they", "our", "your", "you", "its", "his", "her", "she", "him",
            "been", "can", "could", "should", "would", "may", "might", "must", "not", "only", "also",
        }
        filtered = []
        for t in tokens:
            if len(t) < 4:
                continue
            if t in stop:
                continue
            filtered.append(t)
        return list(dict.fromkeys(filtered))[:24]

    def _score_sentence(self, sentence: str, terms: List[str], position: int) -> float:
        s = sentence.lower()
        score = 0.0
        if position == 0:
            score += 1.2
        if len(sentence) < 40:
            score -= 0.4
        if len(sentence) > 260:
            score -= 0.2
        for term in terms:
            if term in s:
                score += 1.5
        if re.search(r"\b\d{2,}%\b|\b\d+(?:\.\d+)?x\b|\b\d{4}\b", sentence):
            score += 0.7
        if any(k in s for k in ["benchmark", "api", "sdk", "release", "deploy", "inference", "ollama", "llm", "rag", "agent", "open source"]):
            score += 0.8
        return score

    def _normalize_summary_output(self, text: str, max_words: int = 120) -> str:
        clean = self._clean_text(text)
        if not clean:
            return ""
        words = clean.split()
        if len(words) <= max_words:
            return clean
        return " ".join(words[:max_words]).rstrip(".,;:") + "..."

    def _extract_page_metadata(self, url: str) -> Dict:
        if not url:
            return {}
        scrapling_data = self._extract_with_scrapling(url)
        best_summary = (scrapling_data.get("summary", "") if scrapling_data else "").strip()
        best_image = (scrapling_data.get("image_url", "") if scrapling_data else "").strip()
        try:
            r = requests.get(url, timeout=12, headers={"User-Agent": "Mozilla/5.0"}, allow_redirects=True)
            r.raise_for_status()
            html_text = r.text

            if trafilatura is not None:
                try:
                    extracted = trafilatura.extract(
                        html_text,
                        include_tables=False,
                        include_comments=False,
                        favor_precision=True,
                    )
                    if extracted and len(extracted.strip()) > len(best_summary):
                        best_summary = extracted.strip()[:20000]
                except Exception:
                    pass

            soup = BeautifulSoup(html_text, "html.parser")
            summary = self._extract_main_content(soup)
            image_url = self._extract_best_image(soup, url)

            if len(summary) > len(best_summary):
                best_summary = summary
            if not best_image and image_url:
                best_image = image_url

            if len(best_summary) < 300:
                meta_desc = soup.find("meta", attrs={"name": "description"})
                if meta_desc and meta_desc.get("content"):
                    candidate = meta_desc.get("content", "").strip()
                    if len(candidate) > len(best_summary):
                        best_summary = candidate

            if not best_summary:
                og_desc = soup.find("meta", attrs={"property": "og:description"})
                if og_desc and og_desc.get("content"):
                    best_summary = og_desc.get("content", "").strip()

            if not best_summary:
                p = soup.find("p")
                if p:
                    best_summary = p.get_text(" ", strip=True)

            return {"summary": best_summary, "image_url": best_image}
        except Exception:
            if best_summary or best_image:
                return {"summary": best_summary, "image_url": best_image}
            return {}

    def _extract_with_scrapling(self, url: str) -> Dict:
        if self.fetcher is None:
            return {}
        try:
            resp = self.fetcher.get(url, timeout=12000)
            summary = ""
            image_url = ""

            summary = (resp.css('meta[name="description"]::attr(content)').get() or "").strip()
            if not summary:
                summary = (resp.css('meta[property="og:description"]::attr(content)').get() or "").strip()
            if not summary:
                summary = (resp.css("p::text").get() or "").strip()

            image_url = (resp.css('meta[property="og:image"]::attr(content)').get() or "").strip()
            if not image_url:
                image_url = (resp.css('meta[name="twitter:image"]::attr(content)').get() or "").strip()
            if not image_url:
                image_url = (resp.css("img::attr(src)").get() or "").strip()

            if summary or image_url:
                return {"summary": summary, "image_url": image_url}
            return {}
        except Exception:
            return {}

    def _extract_main_content(self, soup: BeautifulSoup) -> str:
        for bad in soup(["script", "style", "noscript", "iframe", "header", "footer", "nav", "aside"]):
            bad.decompose()

        containers = []
        article = soup.find("article")
        if article:
            containers.append(article)

        selectors = [
            {"name": "div", "attrs": {"class": re.compile(r"(article|content|post|entry|story|main)", re.I)}},
            {"name": "section", "attrs": {"class": re.compile(r"(article|content|post|entry|story|main)", re.I)}},
            {"name": "main", "attrs": {}},
        ]
        for sel in selectors:
            node = soup.find(sel["name"], attrs=sel.get("attrs", {}))
            if node:
                containers.append(node)

        best_text = ""
        for container in containers:
            paragraphs = [p.get_text(" ", strip=True) for p in container.find_all("p")]
            paragraphs = [p for p in paragraphs if len(p) > 40]
            text = "\n\n".join(paragraphs)
            if len(text) > len(best_text):
                best_text = text

        if len(best_text) < 300:
            paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
            paragraphs = [p for p in paragraphs if len(p) > 40]
            best_text = "\n\n".join(paragraphs)

        return best_text[:20000]

    def _extract_best_image(self, soup: BeautifulSoup, base_url: str) -> str:
        candidates = []

        for attr_name, attr_val in [
            ("property", "og:image"),
            ("name", "twitter:image"),
            ("property", "og:image:url"),
        ]:
            meta = soup.find("meta", attrs={attr_name: attr_val})
            if meta and meta.get("content"):
                candidates.append(meta.get("content", "").strip())

        for img in soup.find_all("img"):
            src = (img.get("src") or img.get("data-src") or "").strip()
            if not src:
                continue
            width = img.get("width")
            height = img.get("height")
            if width and height:
                try:
                    if int(width) < 200 or int(height) < 120:
                        continue
                except Exception:
                    pass
            candidates.append(src)

        for c in candidates:
            if not c:
                continue
            if c.startswith("data:"):
                continue
            abs_url = self._absolute_url(base_url, c)
            if self._looks_like_bad_image(abs_url):
                continue
            return abs_url
        return ""

    def _absolute_url(self, base_url: str, path: str) -> str:
        if path.startswith("//"):
            return "https:" + path
        return urljoin(base_url, path)

    def _looks_like_bad_image(self, image_url: str) -> bool:
        bad_tokens = [
            "logo",
            "icon",
            "avatar",
            "favicon",
            "sprite",
            "placeholder",
            "default-image",
            "default_image",
            "no-image",
            "no_image",
            "blank",
            "spacer",
            "pixel",
            "ads",
            "banner-small",
        ]
        lowered = image_url.lower()
        return any(t in lowered for t in bad_tokens)

    def rank_articles(self, articles: List[Dict]) -> List[Dict]:
        priority = {"high": 3, "medium": 2, "low": 1}
        return sorted(
            articles,
            key=lambda x: (
                x.get("relevance", 0),
                priority.get(x["importance"], 0),
                x.get("score", 0),
            ),
            reverse=True,
        )

    def _relevance_score(self, title: str, summary: str, field: str) -> int:
        text = f"{title} {summary}".lower()
        field_lower = field.lower().strip()
        
        # Dynamic scoring based on the actual requested topic
        score = 0
        
        # Check if the full field name appears
        if field_lower in text:
            score += 6
        
        # Check individual words from the field
        field_words = [w for w in field_lower.split() if len(w) >= 3]
        for word in field_words:
            if word in text:
                score += 2
        
        # Penalize clearly off-topic content
        negative = [
            "stock", "etf", "price target", "nasdaq", "dow jones",
            "marketbeat", "investor", "shares", "celebrity", "gossip",
        ]
        for n in negative:
            if n in text:
                score -= 2
        
        return score

    def deduplicate(self, articles: List[Dict]) -> List[Dict]:
        seen_titles = set()
        unique = []
        for a in articles:
            title_key = a["title"][:50].lower()
            if title_key not in seen_titles:
                seen_titles.add(title_key)
                unique.append(a)
        return unique

    def _extract_domain(self, url: str) -> str:
        try:
            domain = url.split("//")[-1].split("/")[0]
            return domain.replace("www.", "")
        except Exception:
            return "Unknown"
