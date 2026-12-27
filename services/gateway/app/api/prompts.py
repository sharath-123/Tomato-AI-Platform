import re
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from services.gateway.app.core.database import get_db
from services.gateway.app.models.prompt import Prompt, PromptVersion
from services.gateway.app.schemas.prompt import (
    CreatePromptRequest,
    CreatePromptVersionRequest,
    RenderPromptRequest,
)

router = APIRouter(prefix="/api/prompts", tags=["Prompt Registry"])


def validate_variables(template: str, variables: list[str]):
    if len(variables) != len(set(variables)):
        raise HTTPException(
            status_code=400,
            detail="Duplicate variable names are not allowed",
        )

    if any(not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", name) for name in variables):
        raise HTTPException(
            status_code=400,
            detail="Variable names must be valid identifiers",
        )

    placeholders = set(re.findall(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}", template))

    if placeholders != set(variables):
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Declared variables must match template placeholders",
                "placeholders": sorted(placeholders),
                "declared_variables": sorted(variables),
            },
        )


def render_template(template: str, variables: list[str], values: dict):
    missing = set(variables) - set(values)
    extra = set(values) - set(variables)

    if missing:
        raise HTTPException(
            status_code=400,
            detail={"message": "Missing prompt variables", "variables": sorted(missing)},
        )

    if extra:
        raise HTTPException(
            status_code=400,
            detail={"message": "Unexpected prompt variables", "variables": sorted(extra)},
        )

    return re.sub(
        r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}",
        lambda match: str(values[match.group(1)]),
        template,
    )


@router.post("")
async def create_prompt(
    payload: CreatePromptRequest,
    db: AsyncSession = Depends(get_db),
):
    validate_variables(payload.template, payload.variables)

    prompt = Prompt(
        id=str(uuid.uuid4()),
        name=payload.name.strip(),
        description=payload.description,
        active_version=1,
    )

    db.add(prompt)
    await db.flush()

    version = PromptVersion(
        id=str(uuid.uuid4()),
        prompt_id=prompt.id,
        version=1,
        template=payload.template,
        variables=payload.variables,
    )

    db.add(version)

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A prompt with this name already exists",
        )

    return {
        "id": prompt.id,
        "name": prompt.name,
        "active_version": 1,
        "message": "Prompt created successfully",
    }


@router.post("/{name}/versions")
async def create_prompt_version(
    name: str,
    payload: CreatePromptVersionRequest,
    db: AsyncSession = Depends(get_db),
):
    validate_variables(payload.template, payload.variables)

    result = await db.execute(
        select(Prompt).where(Prompt.name == name)
    )
    prompt = result.scalar_one_or_none()

    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt not found")

    result = await db.execute(
        select(func.max(PromptVersion.version)).where(
            PromptVersion.prompt_id == prompt.id
        )
    )

    next_version = (result.scalar() or 0) + 1

    version = PromptVersion(
        id=str(uuid.uuid4()),
        prompt_id=prompt.id,
        version=next_version,
        template=payload.template,
        variables=payload.variables,
    )

    db.add(version)
    await db.commit()

    return {
        "prompt": name,
        "version": next_version,
        "message": "New prompt version created",
        "active_version": prompt.active_version,
    }


@router.get("/{name}")
async def get_prompt(
    name: str,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Prompt).where(Prompt.name == name)
    )
    prompt = result.scalar_one_or_none()

    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt not found")

    result = await db.execute(
        select(PromptVersion).where(
            PromptVersion.prompt_id == prompt.id,
            PromptVersion.version == prompt.active_version,
        )
    )
    active = result.scalar_one()

    return {
        "id": prompt.id,
        "name": prompt.name,
        "description": prompt.description,
        "active_version": prompt.active_version,
        "template": active.template,
        "variables": active.variables,
    }


@router.get("/{name}/versions")
async def list_prompt_versions(
    name: str,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Prompt).where(Prompt.name == name)
    )
    prompt = result.scalar_one_or_none()

    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt not found")

    result = await db.execute(
        select(PromptVersion)
        .where(PromptVersion.prompt_id == prompt.id)
        .order_by(PromptVersion.version.desc())
    )

    versions = result.scalars().all()

    return {
        "prompt": name,
        "active_version": prompt.active_version,
        "versions": [
            {
                "version": item.version,
                "template": item.template,
                "variables": item.variables,
                "is_active": item.version == prompt.active_version,
            }
            for item in versions
        ],
    }


@router.post("/{name}/versions/{version}/promote")
async def promote_prompt_version(
    name: str,
    version: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Prompt).where(Prompt.name == name)
    )
    prompt = result.scalar_one_or_none()

    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt not found")

    result = await db.execute(
        select(PromptVersion).where(
            PromptVersion.prompt_id == prompt.id,
            PromptVersion.version == version,
        )
    )

    target = result.scalar_one_or_none()

    if not target:
        raise HTTPException(
            status_code=404,
            detail="Prompt version not found",
        )

    prompt.active_version = version
    await db.commit()

    return {
        "prompt": name,
        "active_version": version,
        "message": "Prompt version promoted successfully",
    }


@router.post("/{name}/render")
async def render_active_prompt(
    name: str,
    payload: RenderPromptRequest,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Prompt).where(Prompt.name == name)
    )
    prompt = result.scalar_one_or_none()

    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt not found")

    result = await db.execute(
        select(PromptVersion).where(
            PromptVersion.prompt_id == prompt.id,
            PromptVersion.version == prompt.active_version,
        )
    )
    active = result.scalar_one()

    rendered = render_template(
        active.template,
        active.variables,
        payload.values,
    )

    return {
        "prompt": name,
        "version": active.version,
        "rendered_prompt": rendered,
    }