import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from .adaptive.params import STEPS
from .schemas_billing import Strict
from .schemas_content import PlainStrict, Skill

Text500 = Annotated[str | None, Field(max_length=500)]


class NewTask(Strict):
    kind: Literal["task", "recommendation"] = "task"
    material_id: uuid.UUID
    class_id: uuid.UUID | None = None
    student_ids: list[uuid.UUID] = Field(default=[], max_length=200)
    due_on: date | None = None
    note: Text500 = None

    @model_validator(mode="after")
    def ok(self):
        if (self.class_id is None) == (not self.student_ids):
            raise ValueError("class_id")
        if self.kind == "recommendation" and not (self.note and len(self.student_ids) == 1):
            raise ValueError("note")  # NTF-04: alasannya wajib supaya bisa ditelusuri
        return self


class NewDate(Strict):
    due_on: date


class NewMessage(Strict):
    class_id: uuid.UUID | None = None
    student_ids: list[uuid.UUID] = Field(default=[], max_length=200)
    body: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def ok(self):
        if (self.class_id is None) == (not self.student_ids):
            raise ValueError("class_id")
        return self


class Goals(Strict):
    goals: list[Literal["school", "exam", "speaking", "travel", "work", "fun"]] = Field(max_length=6)
    focus: list[Skill] = Field(max_length=6)
    confidence: dict[Skill, Annotated[int, Field(ge=1, le=5)]] = {}


class StartAdaptive(Strict):
    mode: Literal["placement", "practice", "check"]
    skill: Skill
    subcompetency_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def ok(self):
        if self.mode == "check" and not self.subcompetency_id or self.mode == "placement" and self.subcompetency_id:
            raise ValueError("subcompetency_id")
        return self


class AdaptiveAnswer(BaseModel):
    model_config = {"extra": "forbid"}
    position: int = Field(ge=0)
    response: dict | None = None


class DimensionScore(PlainStrict):
    score: Literal[*STEPS]
    note: Text500 = None


class Review(PlainStrict):
    dimensions: dict[str, DimensionScore] = Field(max_length=10)
    feedback: str | None = Field(default=None, max_length=2000)


class NewVersion(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    values: dict
    reason: str = Field(min_length=5, max_length=500)
    effective_at: datetime | None = None


class Approval(Strict):
    approved_by: str = Field(min_length=3, max_length=120)
    note: Text500 = None


class Prerequisites(Strict):
    requires: list[uuid.UUID] = Field(max_length=50)


class Preferences(Strict):
    email: bool | None = None
    whatsapp: bool | None = None
    language: Literal["id", "en"] | None = None
