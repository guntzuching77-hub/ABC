import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .models_billing import SKILLS
from .models_content import QUESTION_KINDS
from .schemas import OrgCode, Status
from .schemas_billing import Rupiah, Strict

Skill = Literal[*SKILLS]
Difficulty = Field(ge=1, le=10)


class NewSubcompetency(Strict):
    skill: Skill
    name: str = Field(min_length=2, max_length=120)


class NewObjective(Strict):
    subcompetency_id: uuid.UUID
    name: str = Field(min_length=3, max_length=255)


class TagUpdate(Strict):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    is_draft: bool | None = None
    status: Status | None = None


class CreatorData(Strict):
    display_name: str = Field(min_length=2, max_length=120)
    kind: Literal["training_center", "teacher", "writer"]
    bank_name: str | None = Field(default=None, max_length=80)
    bank_account: str | None = Field(default=None, max_length=40, pattern=r"^[0-9 .-]+$")
    bank_holder: str | None = Field(default=None, max_length=120)


class PlainStrict(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}


class TextBlock(PlainStrict):
    type: Literal["heading", "text"]
    text: str = Field(min_length=1, max_length=20_000)


class MediaBlock(PlainStrict):
    type: Literal["image", "audio", "video", "animation"]
    media_id: uuid.UUID
    caption: str | None = Field(default=None, max_length=300)


Block = Annotated[TextBlock | MediaBlock, Field(discriminator="type")]


class MaterialData(Strict):
    title: str = Field(min_length=3, max_length=160)
    summary: str | None = Field(default=None, max_length=500)
    objective_id: uuid.UUID
    difficulty: int = Difficulty
    price: int = Rupiah
    content: list[Block] = Field(default_factory=list, max_length=100)


class ApproveMaterial(BaseModel):
    publish: bool = True


class RejectMaterial(BaseModel):
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def not_blank(cls, value):
        if len(value.strip()) < 3:
            raise ValueError("reason")
        return value.strip()


class MaterialFlags(BaseModel):
    model_config = {"extra": "forbid"}
    status: Status | None = None
    is_standard: bool | None = None
    is_promoted: bool | None = None


class ProductData(Strict):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    price: int = Rupiah
    per_user: bool = False
    is_promoted: bool = False
    material_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


class NewProduct(ProductData):
    code: str = OrgCode
    model: Literal["monthly", "package", "level", "school"]
    level_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def fits_model(self):
        if (self.model == "level") != (self.level_id is not None):
            raise ValueError("level_id")
        if self.per_user and self.model != "monthly":
            raise ValueError("per_user")
        return self


class NewLicense(Strict):
    product_id: uuid.UUID | None = None
    material_id: uuid.UUID | None = None
    class_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)
    contract_until: date | None = None
    note: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def one_thing(self):
        if (self.product_id is None) == (self.material_id is None) or (self.class_ids and not self.material_id):
            raise ValueError("product_id")
        return self


class Rating(BaseModel):
    stars: int = Field(ge=1, le=5)


class NewShare(BaseModel):
    material_id: uuid.UUID
    to_code: str = Field(min_length=2, max_length=30)


class QuestionData(Strict):
    kind: Literal[*QUESTION_KINDS]
    objective_id: uuid.UUID
    difficulty: int = Difficulty
    points: int = Field(default=1, ge=1, le=100)
    prompt: str = Field(min_length=1, max_length=5000)
    data: dict = Field(default_factory=dict)
    media_id: uuid.UUID | None = None


class Section(Strict):
    skill: Skill
    minutes: int = Field(ge=1, le=180)
    count: int = Field(ge=1, le=100)
    min_difficulty: int = Difficulty
    max_difficulty: int = Difficulty
    subcompetency_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def range_ok(self):
        if self.min_difficulty > self.max_difficulty:
            raise ValueError("min_difficulty")
        return self


class AssessmentData(Strict):
    title: str = Field(min_length=3, max_length=160)
    note: str | None = Field(default=None, max_length=500)
    sections: list[Section] = Field(min_length=1, max_length=12)
    class_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    opens_at: datetime | None = None
    closes_at: datetime | None = None

    @model_validator(mode="after")
    def window_ok(self):
        for value in (self.opens_at, self.closes_at):
            if value and value.tzinfo is None:
                raise ValueError("opens_at")
        if self.opens_at and self.closes_at and self.opens_at >= self.closes_at:
            raise ValueError("closes_at")
        return self


class AssessmentStatus(BaseModel):
    status: Literal["open", "closed"]


class SaveAnswer(BaseModel):
    seq: int = Field(ge=1, le=9_007_199_254_740_991)
    response: dict | None


