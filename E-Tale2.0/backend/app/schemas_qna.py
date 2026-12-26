from typing import Annotated, Literal

from pydantic import BaseModel, Field

Role = Literal["super_admin", "foundation", "principal", "school_admin", "teacher", "student", "parent", "material_creator"]
Question = Annotated[str, Field(min_length=5, max_length=300)]
Answer = Annotated[str, Field(min_length=2, max_length=3000)]


class Trimmed(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}


class FaqData(Trimmed):
    """Dikirim utuh saat menambah maupun mengubah."""
    roles: list[Role] = Field(default=[], max_length=8)
    question_id: Question
    question_en: Question | None = None
    answer_id: Answer
    answer_en: Answer | None = None
    position: int = Field(default=100, ge=1, le=9999)
    published: bool = True


class NewHelpQuestion(Trimmed):
    question: str = Field(min_length=5, max_length=1000)


class HelpAnswer(Trimmed):
    answer: Answer
