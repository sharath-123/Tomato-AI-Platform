from services.gateway.app.routing.circuit_breaker import (
    CircuitBreaker,
    CircuitState,
)


def test_initial_state_is_closed():
    breaker = CircuitBreaker()
    assert breaker.state == CircuitState.CLOSED
    assert breaker.allow_request() is True


def test_opens_after_failure_threshold():
    breaker = CircuitBreaker(failure_threshold=3)

    for _ in range(3):
        breaker.record_failure()

    assert breaker.state == CircuitState.OPEN
    assert breaker.allow_request() is False


def test_success_resets_failures():
    breaker = CircuitBreaker(failure_threshold=3)

    breaker.record_failure()
    breaker.record_success()

    assert breaker.failure_count == 0
    assert breaker.state == CircuitState.CLOSED


def test_half_open_after_recovery_timeout():
    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=0,
    )

    breaker.record_failure()

    assert breaker.state == CircuitState.OPEN

    assert breaker.allow_request() is True
    assert breaker.state == CircuitState.HALF_OPEN


def test_half_open_failure_reopens_circuit():
    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=30,
    )

    # First failure opens the circuit.
    breaker.record_failure()

    assert breaker.state == CircuitState.OPEN

    # Simulate the recovery timeout expiring.
    assert breaker.opened_at is not None
    breaker.opened_at -= 31

    # Circuit allows one trial request.
    assert breaker.allow_request() is True
    assert breaker.state == CircuitState.HALF_OPEN

    # Trial request fails.
    breaker.record_failure()

    # Circuit opens again.
    assert breaker.state == CircuitState.OPEN

    # Recovery timeout has not expired again.
    assert breaker.allow_request() is False


def test_only_one_request_allowed_in_half_open():
    breaker = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=0,
    )

    breaker.record_failure()

    # First request gets the half-open trial.
    assert breaker.allow_request() is True
    assert breaker.state == CircuitState.HALF_OPEN

    # Concurrent/subsequent trial requests are rejected.
    assert breaker.allow_request() is False

    # Successful trial closes the circuit.
    breaker.record_success()

    assert breaker.state == CircuitState.CLOSED
    assert breaker.allow_request() is True
