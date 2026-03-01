"""Tests for circuit breaker."""
import time

from app.core.circuit_breaker import CircuitBreaker


def test_circuit_breaker_initial_state():
    """Test circuit breaker starts closed."""
    cb = CircuitBreaker(failure_threshold=3, timeout_seconds=5)

    assert cb.is_available() is True
    assert cb.state.is_open is False
    assert cb.state.failure_count == 0


def test_circuit_breaker_opens_after_threshold():
    """Test circuit opens after failure threshold."""
    cb = CircuitBreaker(failure_threshold=3, timeout_seconds=5)

    # Record failures
    cb.record_failure()
    assert cb.is_available() is True  # Still closed

    cb.record_failure()
    assert cb.is_available() is True  # Still closed

    cb.record_failure()
    assert cb.is_available() is False  # Now open
    assert cb.state.is_open is True


def test_circuit_breaker_resets_on_success():
    """Test circuit resets on successful call."""
    cb = CircuitBreaker(failure_threshold=3, timeout_seconds=5)

    # Record some failures
    cb.record_failure()
    cb.record_failure()
    assert cb.state.failure_count == 2

    # Success resets
    cb.record_success()
    assert cb.state.failure_count == 0
    assert cb.state.is_open is False


def test_circuit_breaker_reopens_after_timeout():
    """Test circuit closes after timeout (half-open state)."""
    cb = CircuitBreaker(failure_threshold=2, timeout_seconds=1)

    # Open circuit
    cb.record_failure()
    cb.record_failure()
    assert cb.is_available() is False

    # Wait for timeout
    time.sleep(1.1)

    # Should now allow retry (half-open)
    assert cb.is_available() is True
    assert cb.state.is_open is False  # Moved to half-open


def test_circuit_breaker_closes_on_success_after_timeout():
    """Test circuit fully closes on success after timeout."""
    cb = CircuitBreaker(failure_threshold=2, timeout_seconds=1)

    # Open circuit
    cb.record_failure()
    cb.record_failure()
    assert cb.is_available() is False

    # Wait for timeout
    time.sleep(1.1)
    assert cb.is_available() is True

    # Success fully closes circuit
    cb.record_success()
    assert cb.state.failure_count == 0
    assert cb.state.is_open is False


def test_circuit_breaker_reopens_on_failure_after_timeout():
    """Test circuit reopens if failure occurs in half-open state."""
    cb = CircuitBreaker(failure_threshold=2, timeout_seconds=1)

    # Open circuit
    cb.record_failure()
    cb.record_failure()

    # Wait for timeout
    time.sleep(1.1)
    assert cb.is_available() is True  # Half-open

    # Another failure should open again
    cb.record_failure()
    assert cb.is_available() is False


def test_circuit_breaker_get_status():
    """Test circuit breaker status reporting."""
    cb = CircuitBreaker(failure_threshold=3, timeout_seconds=5)

    status = cb.get_status()
    assert status["is_open"] is False
    assert status["failure_count"] == 0
    assert status["last_failure"] is None

    cb.record_failure()
    status = cb.get_status()
    assert status["failure_count"] == 1
    assert status["last_failure"] is not None
