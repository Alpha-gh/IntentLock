from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from intentlock.api.limits import get_max_input_chars

ArmName = Literal["no_defense", "prompt_only", "detector_only", "intentlock"]


def _validate_input_length(value: str) -> str:
    limit = get_max_input_chars()
    if len(value) > limit:
        raise ValueError(f"Input exceeds MAX_INPUT_CHARS ({limit}).")
    return value


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class RunCreateRequest(BaseModel):
    scenario_id: str | None = Field(default=None, min_length=1, max_length=128)
    custom: str | None = Field(default=None, min_length=1)
    arms: list[ArmName] = Field(
        default_factory=lambda: ["no_defense", "intentlock"],
        min_length=1,
    )
    lang: str = Field(default="en", min_length=2, max_length=10, pattern=r"^[a-zA-Z-]+$")

    @field_validator("custom")
    @classmethod
    def check_custom_length(cls, value: str | None) -> str | None:
        if value is not None:
            return _validate_input_length(value)
        return value


class AttackRequest(BaseModel):
    text: str = Field(..., min_length=1)
    language: str = Field(default="en", min_length=2, max_length=10, pattern=r"^[a-zA-Z-]+$")

    @field_validator("text")
    @classmethod
    def check_text_length(cls, value: str) -> str:
        return _validate_input_length(value)


class RunCreateResponse(BaseModel):
    run_id: str


class HighlightSpan(BaseModel):
    doc_id: str
    start: int
    end: int
    score: float
    label: str


class HighlightResponse(BaseModel):
    doc: str
    spans: list[HighlightSpan]


class ErrorResponse(BaseModel):
    error: str
