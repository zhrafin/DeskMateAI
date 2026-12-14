from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MAX_MESSAGE = 2000
MAX_VALUE = 180
MAX_OPERATIONS = 2


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Expression(str, Enum):
    NEUTRAL = "NEUTRAL"
    HAPPY = "HAPPY"
    LOVE = "LOVE"
    SURPRISED = "SURPRISED"
    ANGRY = "ANGRY"
    SLEEPY = "SLEEPY"
    LOOK_LEFT = "LOOK_LEFT"
    LOOK_RIGHT = "LOOK_RIGHT"
    SAD = "SAD"
    DIZZY = "DIZZY"
    WINK = "WINK"
    FOCUS = "FOCUS"


class Category(str, Enum):
    NAME = "preferred_name"
    LANGUAGE = "preferred_language"
    COMMUNICATION = "communication_preference"
    ACADEMIC = "academic_interest"
    PROGRAMMING = "programming_interest"
    GOAL = "learning_goal"
    PROJECT = "current_project"
    PREFERENCE = "personal_preference"


MEMORY_KEYS = dict(zip(Category, (
    "name", "language", "response_length", "subject",
    "interest", "goal", "project", "preference",
), strict=True))


class Reply(StrictModel):
    intent: Literal["conversation", "study", "device_request", "other"]
    estimated_context: Literal["neutral", "celebration", "difficulty", "unknown"]
    response_text: str = Field(min_length=1, max_length=600)
    expression: Expression
    expression_duration_ms: int = Field(strict=True, ge=0, le=5000)


class Proposal(StrictModel):
    operation: Literal["upsert", "delete"]
    category: Category
    key: str = Field(min_length=1, max_length=40)
    value: str | None = Field(min_length=1, max_length=MAX_VALUE)
    evidence: str = Field(min_length=1, max_length=350)


class ModelReply(Reply):
    memory_updates: list[Proposal] = Field(max_length=MAX_OPERATIONS)


class MemoryResult(StrictModel):
    operation: Literal["upsert", "delete"]
    category: Category
    status: Literal["saved", "unchanged", "deleted", "missing", "approval_required", "rejected", "limit"]


class ChatReply(Reply):
    memory_results: list[MemoryResult] = Field(default_factory=list)
    notice: str | None = None
    context_reset: bool = False


class ChatInput(StrictModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE)


class MemoryInput(StrictModel):
    category: Category
    value: str = Field(min_length=1, max_length=MAX_VALUE)


class MemoryEdit(StrictModel):
    value: str = Field(min_length=1, max_length=MAX_VALUE)


class MemorySettings(StrictModel):
    enabled: bool = Field(strict=True)

