"""Lightweight request metrics for Router V3.

Tracks request count, latency, and error rates in-memory.
Thread-safe via simple dict operations (GIL-protected for CPython).
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, List

log = logging.getLogger(__name__)


@dataclass
class RequestMetric:
    """Single request metric."""

    endpoint: str
    latency_ms: float
    status_code: int
    timestamp: float = field(default_factory=time.time)


class MetricsCollector:
    """In-memory metrics collector with basic aggregation."""

    def __init__(self, max_history: int = 10000) -> None:
        self._max_history = max_history
        self._lock = threading.Lock()
        self._requests: List[RequestMetric] = []
        self._start_time = time.time()
        self._counters: Dict[str, int] = {
            "route_requests": 0,
            "batch_requests": 0,
            "route_errors": 0,
            "fallback_routes": 0,
        }

    def record(self, endpoint: str, latency_ms: float, status_code: int) -> None:
        """Record a request metric."""
        metric = RequestMetric(endpoint=endpoint, latency_ms=latency_ms, status_code=status_code)
        with self._lock:
            self._requests.append(metric)
            if len(self._requests) > self._max_history:
                self._requests = self._requests[-self._max_history:]

    def increment(self, counter: str, amount: int = 1) -> None:
        """Increment a named counter."""
        with self._lock:
            self._counters[counter] = self._counters.get(counter, 0) + amount

    def get_summary(self) -> dict:
        """Get metrics summary."""
        with self._lock:
            requests = list(self._requests)
            counters = dict(self._counters)

        if not requests:
            return {
                "uptime_seconds": round(time.time() - self._start_time, 1),
                "total_requests": 0,
                "counters": counters,
                "latency": None,
            }

        latencies = [r.latency_ms for r in requests]
        latencies.sort()
        errors = sum(1 for r in requests if r.status_code >= 400)

        return {
            "uptime_seconds": round(time.time() - self._start_time, 1),
            "total_requests": len(requests),
            "error_count": errors,
            "error_rate": round(errors / len(requests) * 100, 1) if requests else 0,
            "counters": counters,
            "latency": {
                "p50": round(latencies[len(latencies) // 2], 2),
                "p95": round(latencies[int(len(latencies) * 0.95)], 2),
                "p99": round(latencies[int(len(latencies) * 0.99)], 2),
                "max": round(latencies[-1], 2),
                "avg": round(sum(latencies) / len(latencies), 2),
            },
        }


# Global metrics instance
metrics = MetricsCollector()
