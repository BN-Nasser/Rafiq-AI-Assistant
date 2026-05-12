from typing import Callable

from apscheduler.schedulers.background import BackgroundScheduler


class SchedulerTool:
    def __init__(self):
        self.scheduler = BackgroundScheduler()

    def schedule_daily(self, func: Callable, hour: int = 7, minute: int = 0) -> str:
        self.scheduler.add_job(
            func,
            trigger="cron",
            hour=hour,
            minute=minute,
            id="daily_briefing",
            replace_existing=True,
        )
        if not self.scheduler.running:
            self.scheduler.start()
        return f"Briefing scheduled daily at {hour:02d}:{minute:02d}"

    def run_now(self, func: Callable) -> None:
        func()

    def stop(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown()