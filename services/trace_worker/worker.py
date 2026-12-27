
import asyncio
import json
import logging
from uuid import uuid4

from redis.exceptions import ResponseError
from sqlalchemy import select

from services.gateway.app.core.database import (
    AsyncSessionLocal,
    init_db,
    close_db,
)
from services.gateway.app.core.redis_client import (
    redis_client,
    close_redis_connection,
)
from services.gateway.app.models.trace import Trace
from services.gateway.app.core.trace_publisher import TRACE_STREAM

logger = logging.getLogger("tomato.trace_worker")

GROUP = "tomato-trace-workers"
CONSUMER = f"worker-{uuid4()}"


async def ensure_consumer_group():
    try:
        await redis_client.xgroup_create(
            TRACE_STREAM,
            GROUP,
            id="0",
            mkstream=True,
        )
    except ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


async def save_trace(event: dict):
    async with AsyncSessionLocal() as session:
        existing = await session.execute(
            select(Trace).where(Trace.request_id == event["request_id"])
        )

        if existing.scalar_one_or_none():
            return

        trace = Trace(
            id=str(uuid4()),
            request_id=event["request_id"],
            team_id=event["team_id"],
            provider=event["provider"],
            model=event["model"],
            status=event.get("status", "success"),
            latency_ms=float(event.get("latency_ms", 0)),
            prompt_tokens=event.get("prompt_tokens"),
            completion_tokens=event.get("completion_tokens"),
            cost_inr=float(event.get("cost_inr", 0)),
            cache_hit=bool(event.get("cache_hit", False)),
            error_type=event.get("error_type"),
        )

        session.add(trace)
        await session.commit()


async def process_messages():
    await ensure_consumer_group()

    logger.info("Trace worker started")

    while True:
        batches = await redis_client.xreadgroup(
            GROUP,
            CONSUMER,
            {TRACE_STREAM: ">"},
            count=20,
            block=3000,
        )

        for _, messages in batches:
            for message_id, fields in messages:
                try:
                    event = json.loads(fields["data"])
                    await save_trace(event)

                    await redis_client.xack(
                        TRACE_STREAM,
                        GROUP,
                        message_id,
                    )

                except Exception:
                    logger.exception(
                        "Failed to process trace event %s",
                        message_id,
                    )


async def main():
    await init_db()

    try:
        await process_messages()
    finally:
        await close_redis_connection()
        await close_db()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
