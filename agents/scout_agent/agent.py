import time
import logging
from typing import List, Dict, Any, Optional
from graph.state import GraphState
from graph.agent_types.base import BaseAgent
from graph.agent_types.base import SCOUT, REPORT, RUNNING, DONE, ERROR
from agents.scout_agent.core import ScoutCore

logger = logging.getLogger(__name__)

class ScoutAgent(BaseAgent):
    name = "ScoutAgent"

    def __init__(self):
        self.core = ScoutCore()
        self._start_time = time.time()

    def _elapsed(self) -> float:
        return time.time() - self._start_time

    def _emit(self, state: GraphState, step: str, status: str, action: str = ""):
        self.emit(state, step, status, action, self._elapsed())

    async def run(self, state: GraphState) -> GraphState:
        self._start_time = time.time()
        intent = state.get("intent")

        if intent == "topic_report":
            return await self._run_topic_report(state)
        else:
            return await self._run_news_scout(state)

    async def _run_news_scout(self, state: GraphState) -> GraphState:
        from agents.scout_agent.tools.source_manager_tool import SourceManagerTool
        from utils.parsing import safe_int
        sm = SourceManagerTool()

        config = sm.get_interests_config()
        topics = config.get("interests", [])
        max_articles = safe_int(config.get("max_topics", 20), 20)

        if not topics:
            field_data = sm.get_user_field()
            topics = field_data.get("sub_fields", [])
            if not topics and field_data.get("field"):
                topics = [field_data["field"]]

        if not topics:
            prefs = state.get("user_preferences") or {}
            topics = prefs.get("interests", [])

        if not topics:
            topics = ["AI", "Technology", "Machine Learning"]

        logger.info(f"[Scout] Topics loaded: {topics}")
        
        articles_per_topic = max(3, max_articles // len(topics))
        
        all_articles = []
        seen_urls = set()
        
        for topic in topics:
            try:
                topic_articles = self.core.search_topic(topic, max_results=articles_per_topic)
                for a in topic_articles:
                    if a["url"] not in seen_urls:
                        seen_urls.add(a["url"])
                        all_articles.append(a)
            except Exception as e:
                logger.error(f"News scout failed for topic {topic}: {e}")

        all_articles = all_articles[:max_articles]
        if all_articles:
            self._emit(state, "scout", "running", "Reading article contents...")
            all_articles = self.core.enrich_articles(all_articles, max_to_enrich=5)
        
        state["briefing_news"] = all_articles
        return state

    async def _run_topic_report(self, state: GraphState) -> GraphState:
        topics = state.get("scout_topics", [])
        max_articles = state.get("scout_max_articles", 10)

        if not topics:
            state.setdefault("errors", []).append("No topics provided for topic_report")
            state["chat_reply"] = "I couldn't identify the research topics. Please try again."
            return state

        self._emit(state, SCOUT, RUNNING, f"Starting research for {len(topics)} topics...")

        all_articles = []
        articles_per_topic = {}
        articles_per_topic_target = max(1, max_articles // len(topics))

        for topic in topics:
            self._emit(state, SCOUT, RUNNING, f"Searching articles for: {topic}")
            try:
                topic_articles = self.core.search_topic(
                    topic=topic,
                    max_results=articles_per_topic_target
                )
                for a in topic_articles:
                    a["topic"] = topic
                articles_per_topic[topic] = topic_articles
                all_articles.extend(topic_articles)
                self._emit(state, SCOUT, RUNNING, f"Found {len(topic_articles)} articles about {topic}")
            except Exception as e:
                state.setdefault("errors", []).append(
                    f"Scout failed for topic '{topic}': {str(e)}"
                )

        all_articles.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)
        all_articles = all_articles[:max_articles]

        if all_articles:
            all_articles = self.core.enrich_articles(all_articles, max_to_enrich=5)

        state["scout_combined_articles"] = all_articles
        state["scout_articles_per_topic"] = articles_per_topic
        state["articles"] = all_articles

        self._emit(state, SCOUT, DONE, "Search completed successfully.")

        self._emit(state, REPORT, RUNNING, "Generating Word and PDF reports...")
        try:
            res = self.core.generate_report(topics, all_articles)
            state["report_path_word"] = res.get("word")
            state["report_path_pdf"] = res.get("pdf")
            state["scout_report_word"] = res.get("word")
            state["scout_report_pdf"] = res.get("pdf")
        except Exception as e:
            state.setdefault("errors", []).append(f"Report generation failed: {str(e)}")
            logger.error(f"Report generation error: {e}")

        self._emit(state, REPORT, DONE, "Report generation completed.")

        topic_list = ", ".join(topics)
        state["chat_reply"] = (
            f"A comprehensive report has been generated for: {topic_list}\n"
            f"Articles found: {len(all_articles)}\n"
            f"The report is ready for download below."
        )
        state["intent"] = "topic_report"

        return state

async def run(state: GraphState) -> dict:
    """Entry point for the scout agent node."""
    agent = ScoutAgent()
    updated_state = await agent.run(state)
    return dict(updated_state)
