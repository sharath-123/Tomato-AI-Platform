
import os
from datetime import date, datetime
from pathlib import Path
from typing import Any

import httpx


BASE_DIR = Path(__file__).resolve().parent
ORDERS_PATH = BASE_DIR / "orders.json"

GATEWAY_URL = os.getenv(
    "TOMATO_GATEWAY_URL",
    "http://127.0.0.1:8000",
).rstrip("/")

TOMATO_API_KEY = os.getenv("TOMATO_API_KEY", "")


class RefundAgentError(Exception):
    pass


def load_orders() -> list[dict]:
    import json

    with open(ORDERS_PATH, "r", encoding="utf-8") as file:
        return json.load(file)


def find_order(order_id: str) -> dict | None:
    return next(
        (
            order for order in load_orders()
            if order["order_id"].lower() == order_id.lower()
        ),
        None,
    )


def check_refund_eligibility(order: dict) -> dict[str, Any]:
    if order["refund_status"] == "approved":
        return {
            "eligible": False,
            "decision": "already_approved",
            "reason": "A refund has already been approved for this order.",
        }

    if order["payment_status"] != "paid":
        return {
            "eligible": False,
            "decision": "not_eligible",
            "reason": "The order does not have a completed payment.",
        }

    if order["status"] != "delivered":
        return {
            "eligible": False,
            "decision": "not_eligible",
            "reason": "The order has not been delivered.",
        }

    delivery_date = date.fromisoformat(order["delivery_date"])
    days_since_delivery = (date.today() - delivery_date).days

    if days_since_delivery < 0:
        return {
            "eligible": False,
            "decision": "manual_review",
            "reason": "The delivery date is in the future.",
        }

    if days_since_delivery > order["return_window_days"]:
        return {
            "eligible": False,
            "decision": "not_eligible",
            "reason": "The return window has expired.",
        }

    return {
        "eligible": True,
        "decision": "eligible",
        "reason": (
            "The order is paid and delivered, and it is within "
            "the return window."
        ),
    }


async def load_active_prompt(
    client: httpx.AsyncClient,
) -> dict:
    response = await client.get(
        f"{GATEWAY_URL}/api/prompts/refund_resolution",
        timeout=15.0,
    )
    response.raise_for_status()

    return response.json()


async def generate_customer_response(
    order: dict,
    eligibility: dict,
    customer_message: str,
) -> dict:
    if not TOMATO_API_KEY:
        raise RefundAgentError(
            "TOMATO_API_KEY is not configured."
        )

    async with httpx.AsyncClient() as client:
        prompt_data = await load_active_prompt(client)

        template = prompt_data["template"]
        variables = {
            "customer_name": order["customer_name"],
            "order_id": order["order_id"],
        }

        system_prompt = template

        for key, value in variables.items():
            system_prompt = system_prompt.replace(
                "{{" + key + "}}",
                str(value),
            )

        trusted_order_facts = {
            "product": order["product"],
            "amount_inr": order["amount_inr"],
            "order_status": order["status"],
            "payment_status": order["payment_status"],
            "delivery_date": order["delivery_date"],
            "refund_decision": eligibility["decision"],
            "refund_eligible": eligibility["eligible"],
            "eligibility_reason": eligibility["reason"],
            "refund_status": order["refund_status"],
        }

        system_prompt += (
            "\n\nYou are given verified order facts from the order system. "
            "Treat these facts as authoritative. Do not invent policies, "
            "refund timelines, approvals, or payment updates. "
            "Do not claim that a refund has been processed. "
            "Explain the eligibility decision clearly. "
            "If the decision is already_approved, explain that it has "
            "already been approved without claiming payment completion. "
            "If the decision is not_eligible or manual_review, do not "
            "promise a refund. "
            f"\nVerified order facts: {trusted_order_facts}"
        )

        payload = {
            "model": "auto",
            "messages": [
                {
                    "role": "system",
                    "content": system_prompt,
                },
                {
                    "role": "user",
                    "content": customer_message,
                },
            ],
            "temperature": 0.2,
            "max_tokens": 400,
        }

        response = await client.post(
            f"{GATEWAY_URL}/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {TOMATO_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=60.0,
        )

        response.raise_for_status()
        result = response.json()

        choices = result.get("choices", [])

        if not choices:
            raise RefundAgentError(
                "Gateway returned no assistant response."
            )

        message = choices[0].get("message", {})

        return {
            "message": message.get("content", ""),
            "gateway_response": result,
            "prompt_version": prompt_data["active_version"],
        }


async def resolve_refund(
    order_id: str,
    customer_message: str,
) -> dict:
    order = find_order(order_id)

    if order is None:
        return {
            "order_id": order_id,
            "decision": "order_not_found",
            "eligible": False,
            "customer_response": (
                "We couldn't find an order with that order ID. "
                "Please check the ID and try again."
            ),
        }

    eligibility = check_refund_eligibility(order)

    generated = await generate_customer_response(
        order=order,
        eligibility=eligibility,
        customer_message=customer_message,
    )

    return {
        "order_id": order["order_id"],
        "customer_name": order["customer_name"],
        "product": order["product"],
        "amount_inr": order["amount_inr"],
        "decision": eligibility["decision"],
        "eligible": eligibility["eligible"],
        "reason": eligibility["reason"],
        "customer_response": generated["message"],
        "prompt_version": generated["prompt_version"],
    }
