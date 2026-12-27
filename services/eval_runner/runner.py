
import asyncio
import json
import time

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from services.gateway.app.core.database import AsyncSessionLocal
from services.gateway.app.models.prompt import Prompt, PromptVersion
from services.gateway.app.providers.registry import get_provider
from services.gateway.app.core.provider_pricing import get_provider_pricing
from services.gateway.app.core.cost_calculator import calculate_cost_inr


PROVIDER_COOLDOWNS = {}
PROVIDER_COOLDOWN_SECONDS = 60
REQUEST_DELAY_SECONDS = 2

BASE_DIR = Path(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "dataset.json"
REPORT_DIR = BASE_DIR / "reports"


def is_provider_in_cooldown(provider_name: str) -> bool:
    cooldown_until = PROVIDER_COOLDOWNS.get(provider_name)

    if cooldown_until is None:
        return False

    if time.monotonic() >= cooldown_until:
        PROVIDER_COOLDOWNS.pop(provider_name, None)
        return False

    return True


def activate_provider_cooldown(provider_name: str):
    PROVIDER_COOLDOWNS[provider_name] = (
        time.monotonic() + PROVIDER_COOLDOWN_SECONDS
    )


def render_template(template: str, values: dict) -> str:
    rendered = template

    for key, value in values.items():
        rendered = rendered.replace(
            "{{" + key + "}}",
            str(value),
        )

    return rendered


def calculate_keyword_score(
    answer: str,
    expected_keywords: list[str],
) -> dict:
    normalized_answer = answer.lower()

    matched = [
        keyword
        for keyword in expected_keywords
        if keyword.lower() in normalized_answer
    ]

    score = (
        len(matched) / len(expected_keywords)
        if expected_keywords
        else 1.0
    )

    return {
        "score": round(score, 4),
        "matched_keywords": matched,
        "missing_keywords": [
            keyword
            for keyword in expected_keywords
            if keyword not in matched
        ],
        "passed": score >= 0.67,
    }


async def load_prompt_versions(prompt_name: str, versions: list[int]):
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Prompt).where(Prompt.name == prompt_name)
        )

        prompt = result.scalar_one_or_none()

        if prompt is None:
            raise ValueError(f"Prompt not found: {prompt_name}")

        result = await db.execute(
            select(PromptVersion)
            .where(
                PromptVersion.prompt_id == prompt.id,
                PromptVersion.version.in_(versions),
            )
            .order_by(PromptVersion.version)
        )

        records = result.scalars().all()

        found_versions = {record.version for record in records}
        missing = set(versions) - found_versions

        if missing:
            raise ValueError(
                f"Prompt versions not found: {sorted(missing)}"
            )

        return [
            {
                "version": record.version,
                "template": record.template,
                "variables": record.variables,
            }
            for record in records
        ]


async def evaluate_case(
    provider_name: str,
    prompt_version: dict,
    case: dict,
) -> dict:

    if is_provider_in_cooldown(provider_name):
        return {
            "case_id": case["id"],
            "provider": provider_name,
            "prompt_version": prompt_version["version"],
            "status": "rate_limited",
            "error": "Provider is temporarily in cooldown",
        }

    provider = get_provider(provider_name)

    if provider is None:
        return {
            "case_id": case["id"],
            "provider": provider_name,
            "prompt_version": prompt_version["version"],
            "status": "failed",
            "error": "Provider is not configured",
        }

    system_prompt = render_template(
        prompt_version["template"],
        case["variables"],
    )

    messages = [
        {
            "role": "system",
            "content": system_prompt,
        },
        {
            "role": "user",
            "content": case["question"],
        },
    ]

    started_at = time.perf_counter()
    max_attempts = 3

    for attempt in range(max_attempts):
        try:
            response = await provider.chat_completion(
                messages=messages,
                temperature=0,
                max_tokens=250,
            )

            latency_ms = round(
                (time.perf_counter() - started_at) * 1000,
                2,
            )

            answer = (
                response.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
            )

            usage = response.get("usage") or {}

            prompt_tokens = usage.get("prompt_tokens")
            completion_tokens = usage.get("completion_tokens")

            if prompt_tokens is None or completion_tokens is None:
                raise ValueError(
                    "Provider did not return complete token usage"
                )

            pricing = get_provider_pricing(provider_name)

            cost = calculate_cost_inr(
                prompt_tokens=int(prompt_tokens),
                completion_tokens=int(completion_tokens),
                input_price_per_million=pricing["input"],
                output_price_per_million=pricing["output"],
            )

            quality = calculate_keyword_score(
                answer,
                case["expected_keywords"],
            )

            return {
                "case_id": case["id"],
                "provider": provider_name,
                "model": response.get("model", provider.model),
                "prompt_version": prompt_version["version"],
                "answer": answer,
                "latency_ms": latency_ms,
                "prompt_tokens": int(prompt_tokens),
                "completion_tokens": int(completion_tokens),
                "total_tokens": int(prompt_tokens) + int(completion_tokens),
                "cost_inr": str(cost),
                "quality": quality,
                "attempts": attempt + 1,
                "status": "success",
            }

        except Exception as exc:
            status_code = getattr(exc, "status_code", None)

            if status_code == 429:
                if attempt < max_attempts - 1:
                    delay = 5 * (2 ** attempt)

                    print(
                        f"Rate limit from {provider_name}. "
                        f"Retrying in {delay}s..."
                    )

                    await asyncio.sleep(delay)
                    continue

                activate_provider_cooldown(provider_name)

                return {
                    "case_id": case["id"],
                    "provider": provider_name,
                    "model": provider.model,
                    "prompt_version": prompt_version["version"],
                    "latency_ms": round(
                        (time.perf_counter() - started_at) * 1000,
                        2,
                    ),
                    "attempts": attempt + 1,
                    "status": "rate_limited",
                    "error": str(exc),
                }

            return {
                "case_id": case["id"],
                "provider": provider_name,
                "model": provider.model,
                "prompt_version": prompt_version["version"],
                "latency_ms": round(
                    (time.perf_counter() - started_at) * 1000,
                    2,
                ),
                "attempts": attempt + 1,
                "status": "failed",
                "error": str(exc),
            }


async def run_evaluation(
    prompt_name: str,
    versions: list[int],
    providers: list[str],
):
    with open(DATASET_PATH, "r", encoding="utf-8") as file:
        dataset = json.load(file)

    prompt_versions = await load_prompt_versions(
        prompt_name,
        versions,
    )

    results = []

    for version in prompt_versions:
        for provider_name in providers:
            for case in dataset:
                print(
                    f"Evaluating v{version['version']} | "
                    f"{provider_name} | {case['id']}"
                )

                result = await evaluate_case(
                    provider_name,
                    version,
                    case,
                )

                results.append(result)

                await asyncio.sleep(REQUEST_DELAY_SECONDS)

    successful = [
        item for item in results
        if item["status"] == "success"
    ]

    failed = [
        item for item in results
        if item["status"] == "failed"
    ]

    rate_limited = [
        item for item in results
        if item["status"] == "rate_limited"
    ]

    total = len(successful)

    summary = {
        "prompt_name": prompt_name,
        "versions": versions,
        "providers": providers,
        "total_cases": len(results),
        "successful_cases": total,
        "failed_cases": len(failed),
        "rate_limited_cases": len(rate_limited),
        "average_latency_ms": round(
            sum(item["latency_ms"] for item in successful) / total,
            2,
        ) if total else 0,
        "average_keyword_score": round(
            sum(item["quality"]["score"] for item in successful) / total,
            4,
        ) if total else 0,
        "total_cost_inr": str(
            sum(
                (Decimal(item["cost_inr"]) for item in successful),
                Decimal("0"),
            ).quantize(Decimal("0.000001"))
        ),
    }

    report = {
        "run_id": f"eval-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "summary": summary,
        "results": results,
    }

    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    report_path = REPORT_DIR / f"{report['run_id']}.json"

    with open(report_path, "w", encoding="utf-8") as file:
        json.dump(report, file, indent=2, ensure_ascii=False)

    print("\nEvaluation completed.")
    print(json.dumps(summary, indent=2))
    print(f"\nReport saved: {report_path}")

    return report


if __name__ == "__main__":
    asyncio.run(
        run_evaluation(
            prompt_name="refund_resolution",
            versions=[1, 2],
            providers=["gemini", "groq"],
        )
    )
