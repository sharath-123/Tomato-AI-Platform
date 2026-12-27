from pydantic import BaseModel, Field, ConfigDict
from typing import Any


class CreatePromptRequest(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str = ""
    template: str = Field(min_length=1)
    variables: list[str] = Field(default_factory=list)


class CreatePromptVersionRequest(BaseModel):
    template: str = Field(min_length=1)
    variables: list[str] = Field(default_factory=list)


class RenderPromptRequest(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


class PromptVersionResponse(BaseModel):
    version: int
    template: str
    variables: list[str]

    model_config = ConfigDict(from_attributes=True)


class PromptResponse(BaseModel):
    id: str
    name: str
    description: str
    active_version: int

    model_config = ConfigDict(from_attributes=True)
    