
import json
import logging
from datetime import datetime, timezone

from services.gateway.app.core.redis_client import redis_client

logger = logging.getLogger(__name__)

TRACE_STREAM = "tomato:traces"


async def publish_trace(event: dict) -> bool:
    """Publish trace metadata to Redis Streams without blocking the response on failure."""
    try:
        payload = {
            **event,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        await redis_client.xadd(
            TRACE_STREAM,
            {"data": json.dumps(payload, ensure_ascii=False)},
            maxlen=100000,
            approximate=True,
        )
        return True

    except Exception:
        logger.exception("Failed to publish trace event")
        return False
