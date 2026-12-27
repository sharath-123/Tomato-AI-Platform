
import math
import time
from uuid import uuid4

from services.gateway.app.core.redis_client import redis_client


SLIDING_WINDOW_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local request_id = ARGV[4]

-- Remove requests outside the current 60-second window.
redis.call(
    "ZREMRANGEBYSCORE",
    key,
    "-inf",
    now - window_ms
)

local current_count = redis.call("ZCARD", key)

-- Reject the request if the team has reached its RPM limit.
if current_count >= limit then
    local oldest = redis.call("ZRANGE", key, 0, 0, "WITHSCORES")
    local retry_after_ms = window_ms

    if oldest[2] then
        retry_after_ms = tonumber(oldest[2]) + window_ms - now
    end

    return {0, current_count, retry_after_ms}
end

-- Record this request atomically.
redis.call("ZADD", key, now, request_id)
redis.call("PEXPIRE", key, window_ms)

return {1, current_count + 1, 0}
"""


async def check_rate_limit(
    team_id: str,
    rpm_limit: int,
) -> dict:
    if rpm_limit < 1:
        raise ValueError("RPM limit must be at least 1")

    window_ms = 60_000
    now_ms = int(time.time() * 1000)

    redis_key = f"tomato:rate_limit:{team_id}"

    result = await redis_client.eval(
        SLIDING_WINDOW_SCRIPT,
        1,
        redis_key,
        now_ms,
        window_ms,
        rpm_limit,
        str(uuid4()),
    )

    allowed = bool(int(result[0]))
    request_count = int(result[1])
    retry_after_ms = int(result[2])

    return {
        "allowed": allowed,
        "limit": rpm_limit,
        "used": request_count,
        "remaining": max(0, rpm_limit - request_count),
        "retry_after_seconds": (
            math.ceil(retry_after_ms / 1000)
            if not allowed
            else 0
        ),
    }
