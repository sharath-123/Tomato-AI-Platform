
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

import httpx

from services.refund_agent.agent import (
    RefundAgentError,
    resolve_refund,
)


app = FastAPI(
    title="Tomato Refund Resolution Agent",
    description="AI-powered refund support using the Tomato LLM Gateway",
    version="1.0.0",
)


class RefundRequest(BaseModel):
    order_id: str = Field(min_length=1, max_length=50)
    customer_message: str = Field(min_length=3, max_length=3000)


@app.get("/health")
async def health():
    return {
        "service": "refund-resolution-agent",
        "status": "running",
    }


@app.post("/refund/resolve")
async def refund_resolution(payload: RefundRequest):
    try:
        result = await resolve_refund(
            order_id=payload.order_id,
            customer_message=payload.customer_message,
        )

        return result

    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail={
                "message": "Tomato Gateway returned an error",
                "gateway_status": exc.response.status_code,
            },
        ) from exc

    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail="Unable to connect to Tomato Gateway",
        ) from exc

    except RefundAgentError as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc),
        ) from exc
