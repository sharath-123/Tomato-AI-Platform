
import importlib
import os

import pytest  # pyright: ignore[reportMissingImports]

try:
    openai = importlib.import_module("openai")
    APIStatusError = openai.APIStatusError
except (ImportError, AttributeError):
    class APIStatusError(Exception):
        pass


from services.gateway.app.providers.registry import provider_registry



@pytest.mark.asyncio
@pytest.mark.skipif(
    os.getenv("RUN_PROVIDER_SMOKE") != "1",
    reason="Live provider tests are opt-in",
)
async def test_real_provider_smoke():

    assert provider_registry, "No providers configured"

    results = {}

    for name, provider in provider_registry.items():
        print(f"\n{'=' * 40}")
        print(f"Testing provider: {name}")
        print(f"Configured model: {provider.model}")

        try:
            response = await provider.chat_completion(
                messages=[
                    {
                        "role": "user",
                        "content": "Reply with exactly: Tomato is running"
                    }
                ],
                max_tokens=30,
            )

            assert response["choices"]

            results[name] = "SUCCESS"

            print("STATUS: SUCCESS")
            print(
                "Response:",
                response["choices"][0]["message"]["content"]
            )
            print("Usage:", response.get("usage"))

        except APIStatusError as exc:
            results[name] = "FAILED"

            print("HTTP STATUS:", exc.status_code)
            print("ERROR MESSAGE:", exc.message)
            print("ERROR BODY:", exc.body)

        except Exception as exc:
            results[name] = "FAILED"
            print("ERROR:", type(exc).__name__, str(exc))

        finally:
            await provider.client.close()

    print("\nPROVIDER RESULTS:", results)

    assert all(
        result == "SUCCESS" for result in results.values()
    ), f"Provider failures: {results}"
