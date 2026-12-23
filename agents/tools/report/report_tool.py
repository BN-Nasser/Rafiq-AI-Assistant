import logging
import os
import re
from datetime import datetime
from typing import Any, Dict, List

from agents.tools.report.chart_tool import ChartTool
from agents.tools.report.pdf_writer_tool import PDFWriterTool
from agents.tools.report.word_writer_tool import WordWriterTool
from agents.tools.report.templates.base_template import ReportData
from config.config import get_reports_dir

logger = logging.getLogger(__name__)


class ReportTool:
    """
    Generates Word/PDF reports from structured data.
    Not an agent — no LLM reasoning, no state machine.
    Called directly by BriefingAgent and ScoutAgent.
    """
    news_keywords = ["news", "trend", "latest", "today", "update", "breaking", "article", "headlines"]
    research_keywords = ["research", "analysis", "study", "investigation", "deep dive", "explore", "topic"]
    executive_keywords = ["performance", "results", "metrics", "summary", "weekly", "monthly", "kpi", "revenue", "sales", "report", "dashboard"]

    def __init__(self):
        self.word_writer = WordWriterTool()
        self.pdf_writer = PDFWriterTool()
        self.chart_tool = ChartTool()
        self.reports_path = str(get_reports_dir())
        os.makedirs(self.reports_path, exist_ok=True)

    def _slug(self, text: str) -> str:
        s = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_")
        return s.lower()[:80] or "report"

    def _count_matches(self, text: str, keywords: List[str]) -> int:
        lowered = text.lower()
        return sum(1 for k in keywords if k in lowered)

    def _has_numeric_signals(self, text: str) -> bool:
        lowered = text.lower()
        if re.search(r"\d+(?:[.,]\d+)?%", lowered):
            return True
        if re.search(r"\$\s*\d+", lowered):
            return True
        if re.search(r"\b(kpi|revenue|sales|metric|metrics|performance|dashboard|weekly|monthly|results)\b", lowered):
            return True
        nums = re.findall(r"\b\d+(?:[.,]\d+)?\b", lowered)
        return len(nums) >= 3

    def _detect_template(self, text: str) -> str:
        news_score = self._count_matches(text, self.news_keywords)
        research_score = self._count_matches(text, self.research_keywords)
        executive_score = self._count_matches(text, self.executive_keywords)
        if self._has_numeric_signals(text):
            executive_score += 2
        scores = {
            "executive": executive_score,
            "news": news_score,
            "research": research_score,
        }
        top_name = "executive"
        top_score = scores[top_name]
        for name in ["news", "research"]:
            if scores[name] > top_score:
                top_name = name
                top_score = scores[name]
        if list(scores.values()).count(top_score) > 1 or top_score == 0:
            return "executive"
        return top_name

    def _extract_stats(self, text: str) -> Dict[str, Any]:
        stats: Dict[str, Any] = {}
        for line in text.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                k = key.strip(" -\t")
                v = value.strip()
                if k and re.search(r"\d", v):
                    stats[k] = v
        if not stats:
            nums = re.findall(r"\b\d+(?:[.,]\d+)?%?\b", text)
            for i, n in enumerate(nums[:6], start=1):
                stats[f"KPI {i}"] = n
        return stats

    def _extract_news_items(self, text: str) -> List[dict]:
        items = []
        bullets = [line.strip(" -") for line in text.splitlines() if line.strip().startswith("-")]
        for b in bullets:
            items.append({"title": b, "source": "Source", "date": datetime.now().strftime("%Y-%m-%d"), "summary": b, "importance": "medium"})
        if not items:
            pieces = [p.strip() for p in re.split(r"\n\n+", text) if p.strip()]
            for p in pieces[:5]:
                title = p.split(".")[0][:90]
                items.append({"title": title, "source": "Source", "date": datetime.now().strftime("%Y-%m-%d"), "summary": p, "importance": "medium"})
        return items

    def _extract_sections(self, text: str) -> List[dict]:
        sections = []
        chunks = [c.strip() for c in re.split(r"\n\n+", text) if c.strip()]
        for i, chunk in enumerate(chunks[:10], start=1):
            heading = chunk.split(".")[0][:80] or f"Section {i}"
            sections.append({"heading": heading, "content": chunk, "level": 1 if i % 3 != 0 else 2})
        if not sections:
            sections.append({"heading": "Overview", "content": text, "level": 1})
        return sections

    def _build_report_data(self, payload: dict, template: str, charts: list) -> ReportData:
        title = payload.get("title") or f"Rafiq Report {datetime.now().strftime('%Y-%m-%d')}"
        return ReportData(
            title=title,
            subtitle=payload.get("subtitle", ""),
            author=payload.get("author", "Rafiq AI Assistant"),
            date=payload.get("date", datetime.now().strftime("%Y-%m-%d")),
            content=payload.get("content", ""),
            stats=payload.get("stats", {}),
            news_items=payload.get("news_items", []),
            sections=payload.get("sections", []),
            charts=charts,
            trending_topics=payload.get("trending_topics", []),
            template=template,
        )

    def _generate_charts(self, stats: dict) -> tuple:
        """Charts for the numeric stats, and whether one could not be drawn."""
        numeric_stats = {}
        for k, v in stats.items():
            if isinstance(v, (int, float)):
                numeric_stats[k] = float(v)
            else:
                m = re.search(r"\d+(?:[.,]\d+)?", str(v))
                if m:
                    numeric_stats[k] = float(m.group(0).replace(",", ""))
        charts = []
        chart_failed = False
        if numeric_stats:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            chart_path = os.path.join(self.reports_path, "charts", f"chart_{ts}.png")
            os.makedirs(os.path.dirname(chart_path), exist_ok=True)
            try:
                self.chart_tool.bar_chart(numeric_stats, "Key Metrics", chart_path)
            except Exception as e:
                logger.warning(
                    "Report chart generation failed (error category: %s)",
                    type(e).__name__,
                )
            if os.path.exists(chart_path):
                charts.append(chart_path)
            else:
                # The numbers were there but no chart was drawn, so say so
                # instead of handing back a report that looks complete.
                chart_failed = True
        return charts, chart_failed

    def _execute_pipeline(self, text: str, payload: dict, template_pref: str) -> dict:
        if "content" not in payload:
            payload["content"] = text
        if "title" not in payload:
            payload["title"] = f"Rafiq Report - {datetime.now().strftime('%Y-%m-%d')}"
        if "date" not in payload:
            payload["date"] = datetime.now().strftime("%Y-%m-%d")
            
        auto_template = self._detect_template(text)
        selected = auto_template if template_pref == "auto" else template_pref

        if selected == "executive":
            payload.setdefault("stats", self._extract_stats(text))
        if selected == "news":
            payload.setdefault("news_items", self._extract_news_items(text))
        if selected == "research":
            payload.setdefault("sections", self._extract_sections(text))

        charts, chart_failed = self._generate_charts(payload.get("stats", {}))
        
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        data = self._build_report_data(payload, selected, charts)
        filename = f"{self._slug(data.title)}_{ts}.docx"
        word_path = os.path.join(self.reports_path, filename)
        
        self.word_writer.write(data, word_path)
        if not os.path.exists(word_path):
            # Never hand back a Word path for a file that is not there, the same
            # rule the PDF below follows.
            raise RuntimeError("The report file was not written.")

        pdf_path = word_path.replace(".docx", ".pdf")
        pdf_ok = False
        try:
            pdf_ok = bool(
                self.pdf_writer.convert(word_path, pdf_path, report_data=payload)
            )
        except Exception as e:
            logger.warning(
                "Report PDF conversion failed (error category: %s)",
                type(e).__name__,
            )
        if not pdf_ok or not os.path.exists(pdf_path):
            # Never hand back a PDF path for a file that is not there.
            logger.warning("Report PDF was not produced; returning the Word file only")
            pdf_path = None

        return {
            "word": word_path,
            "pdf": pdf_path,
            "template": selected,
            "data": payload,
            # True when the numbers were there but the chart could not be drawn.
            "charts_failed": chart_failed,
        }

    def generate(self, data: str, template: str = "auto") -> dict:
        return self._execute_pipeline(data, {}, template)

    def generate_executive_report(self, stats: dict, title: str) -> dict:
        lines = [title] + [f"{k}: {v}" for k, v in stats.items()]
        content = "\n".join(lines)
        payload = {
            "title": title,
            "date": datetime.now().strftime("%Y-%m-%d"),
            "content": content,
            "stats": stats,
        }
        return self._execute_pipeline(content, payload, "executive")

    def generate_news_report(self, news: list, title: str, trending_topics: list = None) -> dict:
        content = "\n".join([f"- {item.get('title', '')}: {item.get('summary', '')}" for item in news])
        payload = {
            "title": title,
            "date": datetime.now().strftime("%Y-%m-%d"),
            "content": content,
            "news_items": news,
            "trending_topics": trending_topics or [],
        }
        return self._execute_pipeline(content, payload, "news")

    def generate_research_report(self, articles: list, topics: list, title: str, output_dir: str = "data/reports") -> dict:
        # Fallback to research template
        content = "\n\n".join([f"### {a.get('title', '')}\n{a.get('content', '')}" for a in articles])
        payload = {
            "title": title,
            "subtitle": ", ".join(topics),
            "date": datetime.now().strftime("%Y-%m-%d"),
            "content": content,
            "sections": self._extract_sections(content),
        }
        return self._execute_pipeline(content, payload, "research")
