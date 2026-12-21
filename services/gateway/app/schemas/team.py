
from pydantic import BaseModel, Field


class CreateEvalTeamRequest(BaseModel):
    rpm: int | None = Field(default=None, ge=1)
    budget_inr: float | None = Field(default=None, gt=0)
    blocked_topics: list[str] | None = None


class CreateEvalTeamResponse(BaseModel):
    api_key: str
