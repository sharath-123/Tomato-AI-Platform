
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from services.gateway.app.core.config import settings
from services.gateway.app.core.database import get_db
from services.gateway.app.core.security import (
    generate_api_key,
    hash_api_key,
)
from services.gateway.app.models.team import Team, APIKey
from services.gateway.app.providers.registry import get_provider_names
from services.gateway.app.schemas.team import CreateEvalTeamRequest

router = APIRouter(prefix="/api/eval", tags=["Evaluation Hooks"])


@router.post("/team")
async def create_eval_team(
    payload: CreateEvalTeamRequest | None = None,
    db: AsyncSession = Depends(get_db),
):
    if not settings.enable_eval_test_hooks:
        raise HTTPException(
            status_code=404,
            detail="Evaluation hooks are disabled",
        )

    payload = payload or CreateEvalTeamRequest()

    team = Team(
        name=f"eval-team-{uuid.uuid4().hex[:12]}",
        rpm_limit=payload.rpm or 60,
        budget_inr=payload.budget_inr or 1000.0,
        blocked_topics=payload.blocked_topics or [],
        routing_policy=payload.routing_policy,
    )

    api_key = generate_api_key()

    db.add(team)
    await db.flush()

    key_record = APIKey(
        team_id=team.id,
        key_hash=hash_api_key(api_key),
    )

    db.add(key_record)
    await db.commit()

    return {"api_key": api_key}


@router.get("/providers")
async def list_eval_providers():

    if not settings.enable_eval_test_hooks:
        raise HTTPException(
            status_code=404,
            detail="Evaluation hooks are disabled",
        )

    return {
        "providers": get_provider_names()
    }