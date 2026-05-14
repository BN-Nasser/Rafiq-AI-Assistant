import time
from typing import Dict, Any

class ObservabilityManager:
    """
    Monitors Rafiq's health, token usage, and performance.
    """
    def __init__(self):
        self.metrics = {
            "total_tokens": 0,
            "total_requests": 0,
            "avg_latency": 0.0,
            "errors": 0
        }

    def record_request(self, tokens: int, latency: float, success: bool = True):
        self.metrics["total_tokens"] += tokens
        self.metrics["total_requests"] += 1
        # Simple moving average for latency
        self.metrics["avg_latency"] = (self.metrics["avg_latency"] * (self.metrics["total_requests"] - 1) + latency) / self.metrics["total_requests"]
        if not success:
            self.metrics["errors"] += 1

    def get_snapshot(self) -> Dict[str, Any]:
        return self.metrics

observability = ObservabilityManager()
