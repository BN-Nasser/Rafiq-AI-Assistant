import os
import json
import re
from anthropic import Anthropic
from celery.schedules import crontab

class NLScheduler:
    def __init__(self):
        self.client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    def parse_schedule(self, natural_language: str) -> dict:
        prompt = f"Convert this request to a cron expression: \"{natural_language}\"\nReturn JSON only:\n{{\"minute\": \"0\", \"hour\": \"7\", \"day_of_week\": \"*\", \"description\": \"human readable description\"}}"
        
        response = self.client.messages.create(
            model="claude-3-haiku-20240307",
            max_tokens=300,
            messages=[{"role": "user", "content": prompt}]
        )
        
        try:
            match = re.search(r'\{.*\}', response.content[0].text, re.DOTALL)
            return json.loads(match.group()) if match else {}
        except Exception:
            return {}

    def schedule_task(self, task_name: str, natural_time: str, task_function: str, task_kwargs: dict = {}):
        cron_data = self.parse_schedule(natural_time)
        return {
            "task": task_function,
            "schedule": crontab(
                minute=cron_data.get("minute", "0"),
                hour=cron_data.get("hour", "*"),
                day_of_week=cron_data.get("day_of_week", "*")
            ),
            "kwargs": task_kwargs,
            "description": cron_data.get("description", "")
        }

nl_scheduler = NLScheduler()
