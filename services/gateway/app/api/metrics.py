
from datetime import datetime, timedelta, timezone
import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.gateway.app.core.config import settings
from services.gateway.app.core.database import get_db
from services.gateway.app.models.team import Team
from services.gateway.app.models.trace import Trace

router = APIRouter(prefix="/api/admin/metrics", tags=["Admin Metrics"])


async def verify_admin(
    x_tomato_admin_key: str | None = Header(default=None),
):
    configured_key = settings.admin_api_key

    if not configured_key:
        raise HTTPException(
            status_code=503,
            detail="Admin authentication is not configured",
        )

    if not x_tomato_admin_key or not hmac.compare_digest(
        x_tomato_admin_key, configured_key
    ):
        raise HTTPException(status_code=401, detail="Invalid admin API key")


@router.get("")
async def get_dashboard_metrics(
    days: int = Query(default=7, ge=1, le=90),
    _: None = Depends(verify_admin),
    db: AsyncSession = Depends(get_db),
):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    filters = [Trace.created_at >= since]

    # Overall request and billing metrics.
    overall_query = select(
        func.count(Trace.id).label("total_requests"),
        func.count(Trace.id)
        .filter(Trace.status != "success")
        .label("failed_requests"),
        func.coalesce(func.sum(Trace.cost_inr), 0).label("total_spend"),
        func.coalesce(func.sum(Trace.prompt_tokens), 0).label("prompt_tokens"),
        func.coalesce(func.sum(Trace.completion_tokens), 0).label(
            "completion_tokens"
        ),
        func.count(Trace.id)
        .filter(Trace.cache_hit.is_(True))
        .label("cache_hits"),
        func.percentile_cont(0.50)
        .within_group(Trace.latency_ms)
        .label("p50_latency_ms"),
        func.percentile_cont(0.95)
        .within_group(Trace.latency_ms)
        .label("p95_latency_ms"),
    ).where(*filters)

    overall_result = (await db.execute(overall_query)).one()

    total = overall_result.total_requests or 0
    failed = overall_result.failed_requests or 0
    cache_hits = overall_result.cache_hits or 0

    # Provider usage.
    provider_query = (
        select(
            Trace.provider,
            func.count(Trace.id).label("requests"),
            func.coalesce(func.sum(Trace.cost_inr), 0).label("spend_inr"),
        )
        .where(*filters)
        .group_by(Trace.provider)
        .order_by(func.count(Trace.id).desc())
    )

    provider_result = (await db.execute(provider_query)).all()

    # Team spend and usage.
    team_query = (
        select(
            Team.id.label("team_id"),
            Team.name.label("team_name"),
            func.count(Trace.id).label("requests"),
            func.coalesce(func.sum(Trace.cost_inr), 0).label("spend_inr"),
        )
        .join(Trace, Trace.team_id == Team.id)
        .where(*filters)
        .group_by(Team.id, Team.name)
        .order_by(func.sum(Trace.cost_inr).desc())
    )

    team_result = (await db.execute(team_query)).all()

    return {
        "period_days": days,
        "total_requests": total,
        "failed_requests": failed,
        "error_rate_percent": round(
            (failed / total) * 100, 2
        ) if total else 0,
        "total_spend_inr": round(float(overall_result.total_spend or 0), 6),
        "prompt_tokens": int(overall_result.prompt_tokens or 0),
        "completion_tokens": int(overall_result.completion_tokens or 0),
        "total_tokens": int(
            (overall_result.prompt_tokens or 0)
            + (overall_result.completion_tokens or 0)
        ),
        "cache_hits": cache_hits,
        "cache_hit_rate_percent": round(
            (cache_hits / total) * 100, 2
        ) if total else 0,
        "p50_latency_ms": (
            round(float(overall_result.p50_latency_ms), 2)
            if overall_result.p50_latency_ms is not None else None
        ),
        "p95_latency_ms": (
            round(float(overall_result.p95_latency_ms), 2)
            if overall_result.p95_latency_ms is not None else None
        ),
        "providers": [
            {
                "provider": row.provider,
                "requests": row.requests,
                "spend_inr": round(float(row.spend_inr), 6),
            }
            for row in provider_result
        ],
        "teams": [
            {
                "team_id": row.team_id,
                "team_name": row.team_name,
                "requests": row.requests,
                "spend_inr": round(float(row.spend_inr), 6),
            }
            for row in team_result
        ],
    }
