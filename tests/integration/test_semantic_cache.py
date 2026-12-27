
import pytest

from services.gateway.app.cache.semantic_cache import SemanticCache


@pytest.fixture
async def cache():
    instance = SemanticCache(
        similarity_threshold=0.95,
        ttl_seconds=3600,
    )

    await instance.initialize()

    yield instance

    await instance.close()


@pytest.mark.asyncio
async def test_cache_stores_and_retrieves_response(cache):
    prompt = "What is the refund status of my order?"

    await cache.set(
        team_id="team-test-1",
        prompt=prompt,
        response="Your refund has been processed.",
        provider="gemini",
        model="gemini-test",
    )

    result = await cache.get(
        team_id="team-test-1",
        prompt=prompt,
    )

    assert result is not None
    assert result["response"] == "Your refund has been processed."
    assert result["provider"] == "gemini"


@pytest.mark.asyncio
async def test_cache_is_isolated_between_teams(cache):
    await cache.set(
        team_id="team-test-1",
        prompt="What is my order status?",
        response="Order shipped.",
        provider="gemini",
        model="gemini-test",
    )

    result = await cache.get(
        team_id="team-test-2",
        prompt="What is my order status?",
    )

    assert result is None


@pytest.mark.asyncio
async def test_cache_returns_none_for_unknown_prompt(cache):
    result = await cache.get(
        team_id="team-test-3",
        prompt="A completely unrelated question about astronomy",
    )

    assert result is None


def test_rejects_invalid_cache_configuration():
    with pytest.raises(ValueError):
        SemanticCache(similarity_threshold=1.5)

    with pytest.raises(ValueError):
        SemanticCache(ttl_seconds=0)
