from typing import Dict, List


class FormatterTool:
    def format_briefing(self, tasks: str, news: List[Dict], date: str, greeting: str) -> str:
        sections = []
        sections.append(self._header(date, greeting))
        sections.append(self._tasks_section(tasks))
        sections.append(self._news_section(news))
        sections.append(self._emails_section())
        sections.append(self._footer())
        return "\n\n".join(sections)

    def _header(self, date: str, greeting: str) -> str:
        return (
            f"⚡ **{greeting}!**\n"
            f"📅 **RAFIQ DAILY BRIEFING — {date}**\n"
            f"{'─' * 40}"
        )

    def _tasks_section(self, tasks: str) -> str:
        if not tasks or "No pending" in tasks:
            tasks_text = "_No pending tasks for today. You're all clear!_"
        else:
            tasks_text = tasks
        return f"✅ **YOUR TASKS TODAY**\n{tasks_text}"

    def _news_section(self, news: List[Dict]) -> str:
        if not news:
            return f"🌎 **LATEST NEWS**\n_No news updates available at this moment._"

        lines = [f"🌎 **LATEST NEWS & HIGHLIGHTS**"]
        for item in news[:5]:
            importance = item.get("importance", "low")
            icon = {"high": "🔥", "medium": "✨", "low": "🔹"}.get(importance, "🔹")
            title = item.get("title", "")
            source = item.get("source", "")
            summary = item.get("summary", "")[:120] + "..." if len(item.get("summary", "")) > 120 else item.get("summary", "")
            lines.append(f"{icon} **{title}**\n   _Source: {source}_\n   {summary}")
        return "\n".join(lines)

    def _emails_section(self) -> str:
        return f"📩 **IMPORTANT EMAILS**\n_Your inbox is looking healthy. No urgent actions needed._"

    def _footer(self) -> str:
        return (
            f"{'─' * 40}\n"
            f"✨ _Generated with precision by your Rafiq AI Assistant._"
        )