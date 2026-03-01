"""Circuit breaker for QBO API calls."""
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class CircuitState:
    """Circuit breaker state."""

    failure_count: int = 0
    last_failure_time: Optional[float] = None
    is_open: bool = False
    opened_at: Optional[float] = None


class CircuitBreaker:
    """Simple circuit breaker for QBO API resilience.

    Opens circuit after threshold failures within a window.
    Closes circuit after timeout period.
    """

    def __init__(self, failure_threshold: int = 5, timeout_seconds: int = 60):
        """Initialize circuit breaker.

        Args:
            failure_threshold: Number of failures before opening circuit
            timeout_seconds: Seconds to wait before attempting to close circuit
        """
        self.failure_threshold = failure_threshold
        self.timeout_seconds = timeout_seconds
        self.state = CircuitState()

    def record_success(self) -> None:
        """Record successful call - resets circuit."""
        if self.state.is_open:
            logger.info("Circuit breaker closed after successful call")

        self.state.failure_count = 0
        self.state.last_failure_time = None
        self.state.is_open = False
        self.state.opened_at = None

    def record_failure(self) -> None:
        """Record failed call - may open circuit."""
        now = time.time()
        self.state.failure_count += 1
        self.state.last_failure_time = now

        if self.state.failure_count >= self.failure_threshold and not self.state.is_open:
            self.state.is_open = True
            self.state.opened_at = now
            logger.error(
                f"Circuit breaker opened after {self.state.failure_count} failures",
                extra={"failure_count": self.state.failure_count, "threshold": self.failure_threshold},
            )

    def is_available(self) -> bool:
        """Check if circuit allows calls.

        Returns:
            True if circuit is closed or timeout has elapsed
        """
        if not self.state.is_open:
            return True

        # Check if timeout has elapsed
        now = time.time()
        if self.state.opened_at and (now - self.state.opened_at) >= self.timeout_seconds:
            logger.info("Circuit breaker timeout elapsed, allowing retry")
            # Move to half-open state (next success will close, next failure will re-open)
            self.state.failure_count = self.failure_threshold - 1
            self.state.is_open = False
            return True

        return False

    def get_status(self) -> dict:
        """Get current circuit status for monitoring."""
        return {
            "is_open": self.state.is_open,
            "failure_count": self.state.failure_count,
            "last_failure": datetime.fromtimestamp(self.state.last_failure_time).isoformat()
            if self.state.last_failure_time
            else None,
            "opened_at": datetime.fromtimestamp(self.state.opened_at).isoformat() if self.state.opened_at else None,
        }


# Global circuit breaker instance
qbo_circuit_breaker = CircuitBreaker(
    failure_threshold=settings.QBO_CIRCUIT_BREAKER_THRESHOLD, timeout_seconds=settings.QBO_CIRCUIT_BREAKER_TIMEOUT
)
