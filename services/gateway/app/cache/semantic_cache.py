
import asyncio
import time
from uuid import uuid4

from qdrant_client import AsyncQdrantClient, models

from services.gateway.app.cache.embeddings import (
    EMBEDDING_DIMENSION,
    generate_embedding,
)
from services.gateway.app.core.config import settings


COLLECTION_NAME = "tomato_semantic_cache"
DEFAULT_TTL_SECONDS = 3600
DEFAULT_SIMILARITY_THRESHOLD = 0.95


class SemanticCache:
    def __init__(
        self,
        similarity_threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
    ):
        if not 0 <= similarity_threshold <= 1:
            raise ValueError("Similarity threshold must be between 0 and 1")

        if ttl_seconds <= 0:
            raise ValueError("TTL must be positive")

        self.similarity_threshold = similarity_threshold
        self.ttl_seconds = ttl_seconds

        self.client = AsyncQdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key or None,
        )

    async def initialize(self):
        """Create the Qdrant collection if it does not exist."""
        exists = await self.client.collection_exists(
            collection_name=COLLECTION_NAME
        )

        if not exists:
            await self.client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=models.VectorParams(
                    size=EMBEDDING_DIMENSION,
                    distance=models.Distance.COSINE,
                ),
            )

    async def get(self, team_id: str, prompt: str):
        """Return a semantically similar, unexpired response for a team."""
        if not team_id or not prompt or not prompt.strip():
            return None

        vector = await asyncio.to_thread(
            generate_embedding,
            prompt,
        )

        now = time.time()

        result = await self.client.query_points(
            collection_name=COLLECTION_NAME,
            query=vector,
            query_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="team_id",
                        match=models.MatchValue(value=team_id),
                    ),
                    models.FieldCondition(
                        key="expires_at",
                        range=models.Range(gt=now),
                    ),
                ]
            ),
            limit=1,
            with_payload=True,
        )

        if not result.points:
            return None

        point = result.points[0]

        if point.score < self.similarity_threshold:
            return None

        payload = point.payload or {}

        return {
            "response": payload.get("response"),
            "provider": payload.get("provider"),
            "model": payload.get("model"),
            "similarity": point.score,
        }

    async def set(
        self,
        team_id: str,
        prompt: str,
        response: str,
        provider: str,
        model: str,
    ):
        """Store a response with team isolation and TTL."""
        if not team_id:
            raise ValueError("team_id cannot be empty")

        if not prompt or not prompt.strip():
            raise ValueError("prompt cannot be empty")

        if not response:
            raise ValueError("response cannot be empty")

        vector = await asyncio.to_thread(
            generate_embedding,
            prompt,
        )

        now = time.time()

        await self.client.upsert(
            collection_name=COLLECTION_NAME,
            points=[
                models.PointStruct(
                    id=str(uuid4()),
                    vector=vector,
                    payload={
                        "team_id": team_id,
                        "prompt": prompt,
                        "response": response,
                        "provider": provider,
                        "model": model,
                        "created_at": now,
                        "expires_at": now + self.ttl_seconds,
                    },
                )
            ],
            wait=True,
        )

    async def close(self):
        await self.client.close()
