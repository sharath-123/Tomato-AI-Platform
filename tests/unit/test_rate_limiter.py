
import pytest

from services.gateway.app.core.rate_limiter import check_rate_limit
from services.gateway.app.core.redis_client import redis_client


pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_allows_requests_within_limit():
    team_id = "test-team-within-limit"

    await redis_client.delete(f"tomato:rate_limit:{team_id}")

    try:
        first = await check_rate_limit(team_id, 3)
        second = await check_rate_limit(team_id, 3)
        third = await check_rate_limit(team_id, 3)

        assert first["allowed"] is True
        assert second["allowed"] is True
        assert third["allowed"] is True
        assert third["used"] == 3
        assert third["remaining"] == 0

    finally:
        await redis_client.delete(f"tomato:rate_limit:{team_id}")


async def test_rejects_requests_after_limit():
    team_id = "test-team-over-limit"

    await redis_client.delete(f"tomato:rate_limit:{team_id}")

    try:
        await check_rate_limit(team_id, 2)
        await check_rate_limit(team_id, 2)

        third = await check_rate_limit(team_id, 2)

        assert third["allowed"] is False
        assert third["used"] == 2
        assert third["remaining"] == 0
        assert third["retry_after_seconds"] > 0

    finally:
        await redis_client.delete(f"tomato:rate_limit:{team_id}")


async def test_team_limits_are_isolated():
    team_a = "test-isolated-team-a"
    team_b = "test-isolated-team-b"

    await redis_client.delete(
        f"tomato:rate_limit:{team_a}",
        f"tomato:rate_limit:{team_b}",
    )

    try:
        await check_rate_limit(team_a, 1)

        team_a_second = await check_rate_limit(team_a, 1)
        team_b_first = await check_rate_limit(team_b, 1)

        assert team_a_second["allowed"] is False
        assert team_b_first["allowed"] is True

    finally:
        await redis_client.delete(
            f"tomato:rate_limit:{team_a}",
            f"tomato:rate_limit:{team_b}",
        )


async def test_rejects_invalid_rpm_limit():
    with pytest.raises(ValueError):
        await check_rate_limit("test-invalid-team", 0)
