
import threading
import time
from enum import Enum


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    def __init__(
        self,
        failure_threshold: int = 3,
        recovery_timeout: int = 30,
    ):
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be positive")

        if recovery_timeout < 0:
            raise ValueError("recovery_timeout must be positive")

        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout

        self.failure_count = 0
        self.state = CircuitState.CLOSED
        self.opened_at = None

        self._half_open_probe_in_progress = False
        self._lock = threading.Lock()

    def allow_request(self) -> bool:
        with self._lock:
            if self.state == CircuitState.CLOSED:
                return True

            if self.state == CircuitState.OPEN:
                elapsed = time.monotonic() - self.opened_at

                if elapsed < self.recovery_timeout:
                    return False

                self.state = CircuitState.HALF_OPEN

            if self.state == CircuitState.HALF_OPEN:
                if self._half_open_probe_in_progress:
                    return False

                self._half_open_probe_in_progress = True
                return True

            return False

    def record_success(self):
        with self._lock:
            self.failure_count = 0
            self.state = CircuitState.CLOSED
            self.opened_at = None
            self._half_open_probe_in_progress = False

    def record_failure(self):
        with self._lock:
            self.failure_count += 1

            if (
                self.state == CircuitState.HALF_OPEN
                or self.failure_count >= self.failure_threshold
            ):
                self.state = CircuitState.OPEN
                self.opened_at = time.monotonic()

            self._half_open_probe_in_progress = False
