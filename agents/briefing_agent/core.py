import asyncio
import logging
from datetime import datetime
from typing import List, Dict, Any

from config.config import get_config

logger = logging.getLogger("Rafiq.BriefingCore")

class BriefingCore:
    """
    Pure business logic for assembling a daily briefing.
    No LangGraph dependencies.
    """

    async def run_task_aggregator(self, state: Dict[str, Any]) -> Dict[str, Any]:
        try:
            from agents.tools.tasks.aggregator import TaskAggregator
            config = get_config()
            aggregator = TaskAggregator()
            
            async with asyncio.timeout(15.0):
                # fetch_all is synchronous but we wrap it in case or just call it
                tasks = await asyncio.to_thread(aggregator.fetch_all, config)
                state["briefing_tasks_structured"] = tasks
                # A source that failed must not read as "nothing to do": the
                # aggregator keeps the reasons, and the briefing reports them.
                for reason in getattr(aggregator, "last_errors", []) or []:
                    self._add_error(state, "task_aggregator", reason)
        except asyncio.TimeoutError:
            logger.warning("Task Aggregator timed out (15s)")
            self._add_error(state, "task_aggregator", "Timeout reaching Notion/Calendar.")
        except Exception as e:
            # The exception text can quote what a source was reading, and this
            # section is shown to the user, so the log gets the type only.
            logger.error(
                "Task Aggregator failed (error category: %s)", type(e).__name__
            )
            self._add_error(
                state, "task_aggregator", "Could not read tasks from Notion/Calendar."
            )
            if "briefing_tasks_structured" not in state:
                state["briefing_tasks_structured"] = []
        return state

    async def run_email(self, state: Dict[str, Any]) -> Dict[str, Any]:
        config = get_config().get("integrations", {}).get("email", {})
        if not config.get("enabled", True):
            return state

        try:
            from agents.email_agent.core import EmailAgent
            agent = EmailAgent()
            async with asyncio.timeout(10.0):
                emails = await asyncio.to_thread(agent.get_daily_emails_today, limit=10)
                logger.info(f"Briefing: fetched {len(emails)} emails")
                state["briefing_emails"] = emails
        except asyncio.TimeoutError:
            logger.warning("Email fetch timed out (10s)")
            self._add_error(state, "email", "Timeout fetching emails.")
        except Exception as e:
            logger.error("Email fetch failed (error category: %s)", type(e).__name__)
            self._add_error(state, "email", "Could not fetch emails.")
            state["briefing_emails"] = []
        return state

    async def run_scout(self, state: Dict[str, Any]) -> Dict[str, Any]:
        try:
            from agents.scout_agent.core import ScoutCore
            from agents.scout_agent.tools.source_manager_tool import SourceManagerTool
            core = ScoutCore()

            sm = SourceManagerTool()
            interests_cfg = sm.get_interests_config() or {}
            interests = interests_cfg.get("interests") or []
            max_topics = int(interests_cfg.get("max_topics", 20) or 20)

            if not interests:
                interests = ["AI", "Technology"]

            topic_str = ", ".join(interests) if isinstance(interests, list) else str(interests)
            failed_sources = set()

            # Direct implementation if scout_now is missing or cached
            if not hasattr(core, 'scout_now'):
                logger.info(f"ScoutCore.scout_now missing (cache issue), using internal fallback for '{topic_str}'")
                all_articles = []
                
                # Distribution logic: search aggressively to ensure we hit the total limit
                # We'll request 10 per topic to have a large pool to choose from
                search_limit = 10 
                
                # Create a mapping from expanded topic to simple interest name
                topic_map = {}
                
                for t in interests:
                    expanded = core.expand_topic(t)
                    topic_map[expanded] = t # Map expanded back to simple
                    
                    results = core.search_topic(expanded, max_results=search_limit)
                    # Force the tag back to the SIMPLE name 't'
                    for a in results:
                        a['topic_tag'] = str(t)
                        a['topic'] = str(t)
                    all_articles.extend(results)
                
                seen = set()
                unique = []
                for a in all_articles:
                    if a['url'] not in seen:
                        unique.append(a)
                        seen.add(a['url'])
                
                # Sort by relevance and enforce total limit strictly
                unique.sort(key=lambda x: x.get('relevance_score', 0), reverse=True)
                articles = unique[:max_topics]
                articles = core.enrich_articles(articles)
                failed_sources.update(getattr(core, "source_failures", []) or [])
            else:
                # Call core and then ensure tagging is correct
                result = await asyncio.to_thread(core.scout_now, topic=topic_str, max_results=max_topics * 2)
                articles = result.get("articles", []) or []
                failed_sources.update(result.get("sources_failed") or [])
                
                # Ensure each article has a valid topic_tag from our interests
                for a in articles:
                    matched = False
                    article_topic = a.get('topic', '').lower()
                    for t in interests:
                        if t.lower() in article_topic:
                            a['topic_tag'] = t
                            a['topic'] = t
                            matched = True
                            break
                    if not matched:
                        a['topic_tag'] = a.get('topic', 'General')
                
                articles.sort(key=lambda x: x.get('relevance_score', 0), reverse=True)
                articles = articles[:max_topics]

            logger.info(f"Briefing: scout returned {len(articles)} articles for {len(interests)} interests (Target: {max_topics})")
            if failed_sources:
                # Same section and shape as the other sources that could not be
                # checked: a quiet news day and a day when every source was down
                # must not read the same.
                self._add_error(
                    state,
                    "scout",
                    f"{', '.join(sorted(failed_sources))} did not answer.",
                )
            state["briefing_news"] = articles
            state["briefing_topics"] = interests
            state["briefing_max_topics"] = max_topics
        except Exception as e:
            logger.error("Scout failed (error category: %s)", type(e).__name__)
            self._add_error(state, "scout", "Could not search the news sources.")
            state["briefing_news"] = []
        return state

    async def run_report(self, state: Dict[str, Any]) -> Dict[str, Any]:
        try:
            news = state.get("briefing_news", []) or []
            topics = state.get("briefing_topics", []) or []
            
            if news:
                from agents.scout_agent.core import ScoutCore
                core = ScoutCore()
                scout_articles = []
                for a in news:
                    scout_articles.append({
                        "title": a.get("title", "No title"),
                        "source": a.get("source", "Unknown"),
                        "date": a.get("date") or a.get("published_at") or "Today",
                        "summary": a.get("summary", ""),
                        "takeaways": a.get("takeaways", []),
                        "importance": a.get("importance", "medium"),
                        "url": a.get("url", ""),
                        "image": a.get("image", "") or a.get("image_url", ""),
                        "topic_tag": a.get("topic_tag", (topics[0] if topics else "General")),
                    })
                
                res = await asyncio.to_thread(core.generate_report, topics=topics, articles=scout_articles)
                word = res.get("word", "")
                pdf = res.get("pdf", "")
                data = res.get("data", {})
            else:
                from agents.tools.report.report_tool import ReportTool
                agent = ReportTool()
                summary = state.get("briefing_content", "") or state.get("chat_reply", "") or ""
                fallback_stats = {
                    "Tasks": len(state.get("briefing_tasks_structured", []) or []),
                    "Unread Emails": len([e for e in (state.get("briefing_emails", []) or []) if e.get("is_unread")]),
                    "News Items": 0,
                }
                res = await asyncio.to_thread(
                    agent.generate_executive_report,
                    fallback_stats if not summary.strip() else {"Summary Length": len(summary)},
                    f"Daily Briefing - {datetime.now().strftime('%Y-%m-%d')}",
                )
                word = (res or {}).get("word", "") or ""
                pdf = (res or {}).get("pdf", "") or ""
                data = (res or {}).get("data", {}) or {}

            state["report_path_word"] = word
            state["report_path_pdf"] = pdf
            state["briefing_report_word"] = word
            state["briefing_report_pdf"] = pdf
            state["report_data"] = data
        except Exception as e:
            logger.error(
                "Report generation failed (error category: %s)", type(e).__name__
            )
            self._add_error(state, "report", "Could not build the report.")
        return state

    def assemble(self, state: Dict[str, Any]) -> Dict[str, Any]:
        tasks = state.get("briefing_tasks_structured", [])
        emails = state.get("briefing_emails", [])
        news = state.get("briefing_news", [])
        
        greeting_hour = datetime.now().hour
        greeting = "Good Morning" if greeting_hour < 12 else "Good Afternoon"
        summary = f"### {greeting}!\n\nHere's your briefing for today:\n"
        
        if tasks:
            summary += f"- You have **{len(tasks)}** pending tasks.\n"
        if emails:
            unread = len([e for e in emails if e.get('is_unread')])
            summary += f"- You have **{unread}** unread emails.\n"
        if news:
            summary += f"- There are **{len(news)}** news updates for your interests.\n"

        # A source that failed must not read as "nothing to report".
        errors = state.get("errors") or []
        if errors:
            summary += "\n**Could not check:**\n"
            for err in errors:
                summary += f"- {err}\n"

        summary += "\nCheck the tabs above for full details."
            
        state["chat_reply"] = summary
        state["briefing_content"] = summary
        return state

    def should_generate_report(self, state: Dict[str, Any]) -> bool:
        return True

    def _add_error(self, state: Dict[str, Any], agent: str, error: str):
        if "errors" not in state or state["errors"] is None:
            state["errors"] = []
        state["errors"].append(f"[{agent}] {error}")
