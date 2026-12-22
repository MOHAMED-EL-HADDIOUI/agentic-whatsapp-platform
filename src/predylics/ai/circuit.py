"""Lightweight closed/open/half-open circuit breaker for outbound AI providers."""

import time
from collections.abc import Callable
from typing import Literal

type CircuitState = Literal["closed", "open", "half_open"]


class CircuitOpenError(RuntimeError):
    """Raised immediately when an outbound provider circuit is open."""


class CircuitBreaker:
    """Fail-fast per-adapter breaker preventing sustained slow/down LLM stalls."""

    def __init__(
        self,
        *,
        failure_threshold: int = 3,
        recovery_timeout: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if failure_threshold < 1 or recovery_timeout <= 0:
            raise ValueError("Invalid circuit breaker parameters")
        self._failure_threshold = failure_threshold
        self._recovery_timeout = recovery_timeout
        self._clock = clock
        self._state: CircuitState = "closed"
        self._failures = 0
        self._opened_at: float | None = None

    @property
    def state(self) -> CircuitState:
        if (
            self._state == "open"
            and self._opened_at is not None
            and (self._clock() - self._opened_at) >= self._recovery_timeout
        ):
            return "half_open"
        return self._state

    def allow_request(self) -> bool:
        current = self.state
        if current == "open":
            return False
        if current == "half_open":
            self._state = "half_open"
        return True

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None
        self._state = "closed"

    def record_failure(self) -> None:
        if self._state == "half_open":
            self._state = "open"
            self._opened_at = self._clock()
            self._failures = self._failure_threshold
            return
        self._failures += 1
        if self._failures >= self._failure_threshold:
            self._state = "open"
            self._opened_at = self._clock()
