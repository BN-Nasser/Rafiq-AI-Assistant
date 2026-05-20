import logging

logger = logging.getLogger(__name__)

CODE_KEYWORDS = [
    "code", "python", "javascript", "react", "node",
    "bash", "script", "function", "class", "api",
    "bug", "fix", "implement", "build", "deploy",
    "refactor", "test", "debug", "compile", "run",
    "install", "setup", "configure", "docker",
    "database", "sql", "migrate", "endpoint",
    "frontend", "backend", "server", "cli",
    "كود", "برمجة", "تطوير", "إصلاح", "تنفيذ",
    "اختبار", "ميزة", "سكريبت"
]

RESEARCH_KEYWORDS = [
    "research", "find", "search", "analyze", "report",
    "summary", "trends", "investigate", "compare",
    "review", "study", "survey", "news", "article",
    "بحث", "ابحث", "تقرير", "تحليل", "ملخص"
]

EMAIL_KEYWORDS = [
    "email", "send", "reply", "draft", "message",
    "contact", "write to", "respond", "follow up",
    "إيميل", "ارسل", "رد", "تواصل"
]

FILE_KEYWORDS = [
    "file", "document", "pdf", "excel", "csv",
    "spreadsheet", "analyze file", "read file",
    "ملف", "وثيقة", "تحليل ملف"
]

MEETING_KEYWORDS = [
    "meeting", "call", "schedule", "book", "calendar",
    "appointment", "اجتماع", "موعد", "مكالمة"
]


class TaskClassifier:
    """
    Classifies tasks by type using keyword matching.
    Zero LLM calls. Instant and deterministic.
    """

    TASK_TYPES = [
        "code",
        "research",
        "email",
        "file",
        "meeting",
        "manual"
    ]

    def classify(self, task: dict) -> str:
        """
        Returns task type string:
        code | research | email | file | meeting | manual
        """
        title = task.get("title", "").lower()
        tags = [t.lower() for t in task.get("tags", [])]
        text = title + " " + " ".join(tags)

        scores = {t: 0 for t in self.TASK_TYPES}

        for kw in CODE_KEYWORDS:
            if kw in text:
                scores["code"] += 1

        for kw in RESEARCH_KEYWORDS:
            if kw in text:
                scores["research"] += 1

        for kw in EMAIL_KEYWORDS:
            if kw in text:
                scores["email"] += 1

        for kw in FILE_KEYWORDS:
            if kw in text:
                scores["file"] += 1

        for kw in MEETING_KEYWORDS:
            if kw in text:
                scores["meeting"] += 1

        # Source-based hints
        if "calendar" in task.get("source", []):
            scores["meeting"] += 2

        best = max(scores, key=lambda k: scores[k])
        if scores[best] == 0:
            return "manual"

        logger.debug(
            f"Task '{task['title'][:40]}' "
            f"classified as '{best}' "
            f"(scores: {scores})"
        )
        return best

    def classify_batch(self,
                        tasks: list) -> list:
        """Classifies a list of tasks, adds 'task_type' field."""
        for task in tasks:
            task["task_type"] = self.classify(task)
        return tasks
