"""Retry with exponential backoff and a circuit breaker (Module 10)."""
import threading, time
from functools import wraps


class CircuitOpen(RuntimeError):
    pass


class CircuitBreaker:
    """CLOSED -> (n consecutive failures) -> OPEN -> (cooldown) -> HALF_OPEN -> success closes / failure re-opens."""

    def __init__(self, name, fail_threshold=3, cooldown_s=30.0):
        self.name, self.fail_threshold, self.cooldown_s = name, fail_threshold, cooldown_s
        self.state, self.failures, self.opened_at, self.last_error = "CLOSED", 0, 0.0, None
        self.total_failures = self.total_calls = 0
        self.lock = threading.Lock()

    def call(self, fn, *a, **k):
        with self.lock:
            self.total_calls += 1
            if self.state == "OPEN":
                if time.monotonic() - self.opened_at < self.cooldown_s:
                    raise CircuitOpen(f"{self.name} circuit open: {self.last_error}")
                self.state = "HALF_OPEN"
        try:
            out = fn(*a, **k)
        except Exception as e:
            with self.lock:
                self.failures += 1; self.total_failures += 1; self.last_error = str(e)[:200]
                if self.state == "HALF_OPEN" or self.failures >= self.fail_threshold:
                    self.state, self.opened_at = "OPEN", time.monotonic()
            raise
        with self.lock:
            self.failures, self.state = 0, "CLOSED"
        return out

    def snapshot(self):
        return {"name": self.name, "state": self.state, "consecutive_failures": self.failures, "total_failures": self.total_failures,
                "total_calls": self.total_calls, "last_error": self.last_error}

    def reset(self):
        with self.lock:
            self.state, self.failures, self.last_error = "CLOSED", 0, None


def retry(times=3, base_delay=0.05, exceptions=(OSError, IOError)):
    def deco(fn):
        @wraps(fn)
        def wrap(*a, **k):
            for i in range(times):
                try:
                    return fn(*a, **k)
                except exceptions:
                    if i == times - 1:
                        raise
                    time.sleep(base_delay * (2 ** i))
        return wrap
    return deco
