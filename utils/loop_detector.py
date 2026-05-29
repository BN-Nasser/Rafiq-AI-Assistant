"""
utils/loop_detector.py — Tool Loop Detection Engine
Inspired by OpenClaw's tool-loop-detection.ts (5 detectors).
Prevents agents from wasting tokens in infinite tool-call loops.
"""

import hashlib
import json
import time
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

HISTORY_SIZE = 20
WARNING_THRESHOLD = 8
CRITICAL_THRESHOLD = 15


@dataclass
class LoopDetectionResult:
    stuck: bool = False
    level: str = ""          # "warning" or "critical"
    detector: str = ""       # which detector triggered
    count: int = 0
    message: str = ""


@dataclass
class ToolCallRecord:
    tool_name: str
    args_hash: str
    result_hash: Optional[str] = None
    timestamp: float = field(default_factory=time.time)


class ToolLoopDetector:
    """
    Detects when agents get stuck in repetitive tool-call loops.

    Supports three detection modes:
    1. generic_repeat — same tool+args+result repeated N times
    2. no_progress — same tool+args called but result never changes
    3. ping_pong — alternating between two tool patterns

    Usage:
        detector = ToolLoopDetector()
        detector.record("bash", {"cmd": "pip install X"})
        check = detector.check()
        if check.stuck:
            # break the loop, report failure
    """

    def __init__(self, history_size: int = HISTORY_SIZE,
                 warning_threshold: int = WARNING_THRESHOLD,
                 critical_threshold: int = CRITICAL_THRESHOLD):
        self.history: list[ToolCallRecord] = []
        self.history_size = history_size
        self.warning_threshold = warning_threshold
        self.critical_threshold = critical_threshold

    def _hash(self, data) -> str:
        """Stable hash for tool args or results."""
        serialized = json.dumps(data, sort_keys=True, default=str, ensure_ascii=False)
        return hashlib.sha256(serialized.encode()).hexdigest()[:16]

    def record(self, tool_name: str, args: dict, result: Optional[str] = None):
        """Record a tool call. Call again with result to update outcome."""
        args_hash = self._hash({"tool": tool_name, "args": args})

        if result is not None:
            # Update the last matching record with its result
            for record in reversed(self.history):
                if record.tool_name == tool_name and record.args_hash == args_hash and record.result_hash is None:
                    record.result_hash = self._hash(result)
                    return
            # No matching record found — create a new one with result
            self.history.append(ToolCallRecord(
                tool_name=tool_name,
                args_hash=args_hash,
                result_hash=self._hash(result),
            ))
        else:
            self.history.append(ToolCallRecord(
                tool_name=tool_name,
                args_hash=args_hash,
            ))

        # Trim to sliding window
        if len(self.history) > self.history_size:
            self.history = self.history[-self.history_size:]

    def check(self) -> LoopDetectionResult:
        """Check if the agent is stuck in a loop."""
        if len(self.history) < 3:
            return LoopDetectionResult()

        # ── Detector 1: No-progress streak (same tool+args+result) ──
        last = self.history[-1]
        no_progress_streak = 0
        for record in reversed(self.history):
            if (record.tool_name == last.tool_name
                    and record.args_hash == last.args_hash
                    and record.result_hash is not None
                    and record.result_hash == last.result_hash):
                no_progress_streak += 1
            elif record.args_hash == last.args_hash and record.result_hash is None:
                # Pending result — count as potential repeat
                no_progress_streak += 1
            else:
                break

        if no_progress_streak >= self.critical_threshold:
            msg = (f"CRITICAL: {last.tool_name} repeated {no_progress_streak}x "
                   f"with identical args and no progress. Stopping loop.")
            logger.error(f"[LoopDetector] {msg}")
            return LoopDetectionResult(
                stuck=True, level="critical",
                detector="no_progress", count=no_progress_streak, message=msg,
            )

        if no_progress_streak >= self.warning_threshold:
            msg = (f"WARNING: {last.tool_name} called {no_progress_streak}x "
                   f"with identical args. Consider a different approach.")
            logger.warning(f"[LoopDetector] {msg}")
            return LoopDetectionResult(
                stuck=True, level="warning",
                detector="no_progress", count=no_progress_streak, message=msg,
            )

        # ── Detector 2: Generic repeat (same args, any result) ──
        same_args_count = sum(
            1 for r in self.history
            if r.tool_name == last.tool_name and r.args_hash == last.args_hash
        )
        if same_args_count >= self.critical_threshold:
            msg = (f"CRITICAL: {last.tool_name} called {same_args_count}x "
                   f"with identical arguments. Loop detected.")
            logger.error(f"[LoopDetector] {msg}")
            return LoopDetectionResult(
                stuck=True, level="critical",
                detector="generic_repeat", count=same_args_count, message=msg,
            )

        # ── Detector 3: Ping-pong (alternating between two patterns) ──
        if len(self.history) >= 6:
            signatures = [r.args_hash for r in self.history[-6:]]
            if len(set(signatures)) <= 2:
                is_alternating = all(
                    signatures[i] != signatures[i + 1]
                    for i in range(len(signatures) - 1)
                )
                if is_alternating:
                    msg = (f"WARNING: Ping-pong loop detected — alternating between "
                           f"tool patterns for {len(signatures)} calls.")
                    logger.warning(f"[LoopDetector] {msg}")
                    return LoopDetectionResult(
                        stuck=True, level="warning",
                        detector="ping_pong", count=len(signatures), message=msg,
                    )

        return LoopDetectionResult()

    def reset(self):
        """Clear history — call when starting a new task."""
        self.history.clear()

    def stats(self) -> dict:
        """Return diagnostic stats."""
        if not self.history:
            return {"total_calls": 0, "unique_patterns": 0}
        patterns: dict[str, int] = {}
        for r in self.history:
            patterns[r.args_hash] = patterns.get(r.args_hash, 0) + 1
        most_frequent = max(patterns.items(), key=lambda x: x[1])
        return {
            "total_calls": len(self.history),
            "unique_patterns": len(patterns),
            "most_frequent_count": most_frequent[1],
        }
