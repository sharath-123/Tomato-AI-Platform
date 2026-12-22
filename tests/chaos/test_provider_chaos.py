import pytest  # pyright: ignore[reportMissingImports]

import services.gateway.app.routing.resilience as resilience


class FakeProvider:
    def __init__(self, name: str, should_fail: bool = False):
        self.name = name
        self.should_fail = should_fail
        self.calls = 0

    async def chat_completion(self, messages, **kwargs):
        self.calls += 1

        if self.should_fail:
            raise RuntimeError(f"{self.name} failed")

        return {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": f"Response from {self.name}",
                    }
                }
            ]
        }


@pytest.fixture
def fake_providers(monkeypatch):
    gemini = FakeProvider("gemini")
    groq = FakeProvider("groq")

    providers = {
        "gemini": gemini,
        "groq": groq,
    }

    monkeypatch.setattr(
        resilience,
        "get_provider_names",
        lambda: list(providers.keys()),
    )

    monkeypatch.setattr(
        resilience,
        "get_provider",
        lambda name: providers.get(name),
    )

    resilience.PROVIDER_CIRCUITS.clear()

    yield providers

    resilience.PROVIDER_CIRCUITS.clear()


@pytest.mark.asyncio
async def test_chaos_failure_falls_back_to_alternate_provider(fake_providers):
    response, actual_provider = await resilience.execute_with_fallback(
        messages=[{"role": "user", "content": "Hello"}],
        preferred_provider="gemini",
        generation_options={},
        chaos_provider="gemini",
    )

    assert actual_provider == "groq"
    assert "Response from groq" in response["choices"][0]["message"]["content"]
    assert fake_providers["groq"].calls == 1


@pytest.mark.asyncio
async def test_provider_failure_falls_back_to_alternate_provider(
    fake_providers,
):
    fake_providers["gemini"].should_fail = True

    response, actual_provider = await resilience.execute_with_fallback(
        messages=[{"role": "user", "content": "Hello"}],
        preferred_provider="gemini",
        generation_options={},
    )

    assert actual_provider == "groq"
    assert fake_providers["gemini"].calls == 2
    assert fake_providers["groq"].calls == 1
    assert "Response from groq" in response["choices"][0]["message"]["content"]


@pytest.mark.asyncio
async def test_open_circuit_skips_provider(fake_providers):
    circuit = resilience.get_provider_circuit("gemini")

    for _ in range(circuit.failure_threshold):
        circuit.record_failure()

    assert circuit.allow_request() is False

    response, actual_provider = await resilience.execute_with_fallback(
        messages=[{"role": "user", "content": "Hello"}],
        preferred_provider="gemini",
        generation_options={},
    )

    assert actual_provider == "groq"
    assert fake_providers["gemini"].calls == 0
    assert fake_providers["groq"].calls == 1