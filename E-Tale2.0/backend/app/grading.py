"""ASM-01, ASM-04: bentuk soal, tampilan untuk siswa (tanpa kunci), dan penilaian otomatis."""
import random
import re
from typing import Annotated

from pydantic import BaseModel, Field, ValidationError, model_validator

BLANK = "___"
MANUAL = ("essay", "recording")  # dinilai lewat layanan speaking/writing (ASM-06)
Words = Annotated[str, Field(min_length=1, max_length=500)]
Guide = Annotated[str | None, Field(max_length=2000)]


class Strict(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True, "strict": True}


class MultipleChoice(Strict):
    options: list[Words] = Field(min_length=2, max_length=8)
    correct: int

    @model_validator(mode="after")
    def ok(self):
        if not 0 <= self.correct < len(self.options) or len(set(self.options)) != len(self.options):
            raise ValueError("options")
        return self


class TrueFalse(Strict):
    correct: bool


class Fill(Strict):
    blanks: list[Annotated[list[Words], Field(min_length=1, max_length=20)]] = Field(min_length=1, max_length=20)


class Match(Strict):
    pairs: list[Annotated[list[Words], Field(min_length=2, max_length=2)]] = Field(min_length=2, max_length=12)

    @model_validator(mode="after")
    def ok(self):
        if len({p[0] for p in self.pairs}) != len(self.pairs):
            raise ValueError("pairs")
        return self


class Order(Strict):
    words: list[Words] = Field(min_length=2, max_length=30)


class Essay(Strict):
    guide: Guide = None
    max_words: int | None = Field(default=None, ge=10, le=2000)


class Recording(Strict):
    guide: Guide = None
    max_seconds: int = Field(default=60, ge=5, le=300)


SHAPES = {"multiple_choice": MultipleChoice, "true_false": TrueFalse, "fill": Fill, "match": Match, "order": Order,
          "essay": Essay, "recording": Recording}


def clean(kind: str, prompt: str, data: dict) -> dict | None:
    """Isi soal yang sudah diperiksa, atau None bila tidak lengkap."""
    try:
        result = SHAPES[kind](**data).model_dump()
    except (ValidationError, TypeError):
        return None
    if kind == "fill" and prompt.count(BLANK) != len(result["blanks"]):
        return None
    return result


def shuffled(size: int, rng: random.Random) -> list[int]:
    order = list(range(size))
    while size > 1 and order == list(range(size)):
        rng.shuffle(order)
    return order


def snapshot(question, skill: str, rng: random.Random) -> dict:
    """Salinan soal saat dikerjakan. order = urutan acak pilihan; nomor pilihan di layar adalah posisi acaknya."""
    data = question.data
    size = {"multiple_choice": lambda: len(data["options"]), "match": lambda: len(data["pairs"]),
            "order": lambda: len(data["words"])}.get(question.kind, lambda: 0)()
    return {"kind": question.kind, "code": question.code, "prompt": question.prompt, "points": question.points,
            "difficulty": question.difficulty, "skill": skill, "data": data, "order": shuffled(size, rng),
            "media_id": str(question.media_id) if question.media_id else None}


def student_view(snap: dict) -> dict:
    """Yang boleh sampai ke browser siswa. Tulis satu per satu; jangan pernah menyalin data mentah."""
    kind, data, order = snap["kind"], snap["data"], snap["order"]
    view = {"kind": kind, "prompt": snap["prompt"], "points": snap["points"], "media_id": snap["media_id"]}
    if kind == "multiple_choice":
        view["options"] = [data["options"][i] for i in order]
    elif kind == "fill":
        view["blanks"] = len(data["blanks"])
    elif kind == "match":
        view["left"], view["right"] = [p[0] for p in data["pairs"]], [data["pairs"][i][1] for i in order]
    elif kind == "order":
        view["words"] = [data["words"][i] for i in order]
    elif kind == "essay":
        view["max_words"] = data["max_words"]
    elif kind == "recording":
        view["max_seconds"] = data["max_seconds"]
    return view


def _index(value, size: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < size


def valid_response(snap: dict, response: dict | None) -> bool:
    """Bentuk jawaban dari browser. Rekaman hanya lewat unggahan."""
    if response is None:
        return True
    kind, size = snap["kind"], len(snap["order"])
    name, value = next(iter(response.items())) if len(response) == 1 else (None, None)
    if kind == "multiple_choice":
        return name == "choice" and _index(value, size)
    if kind == "true_false":
        return name == "value" and isinstance(value, bool)
    if kind == "fill":
        return (name == "values" and isinstance(value, list) and len(value) == len(snap["data"]["blanks"])
                and all(isinstance(v, str) and len(v) <= 500 for v in value))
    if kind == "match":
        return name == "pairs" and isinstance(value, list) and len(value) == size and all(v is None or _index(v, size) for v in value)
    if kind == "order":
        return (name == "order" and isinstance(value, list) and len(value) <= size and all(_index(v, size) for v in value)
                and len(set(value)) == len(value))
    return kind == "essay" and name == "text" and isinstance(value, str) and len(value) <= 20_000


def normal(text: str) -> str:
    """Huruf besar, spasi ganda, tanda kutip miring, dan titik di akhir tidak memengaruhi nilai."""
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", text).strip().rstrip(".!?,;").strip().casefold()


def grade(snap: dict, response: dict | None) -> float | None:
    """0..1. None = menunggu penilaian. Soal yang tidak dijawab bernilai 0."""
    kind, data, order = snap["kind"], snap["data"], snap["order"]
    if not response:
        return 0.0
    if kind == "multiple_choice":
        return float(order[response["choice"]] == data["correct"])
    if kind == "true_false":
        return float(response["value"] == data["correct"])
    if kind == "fill":
        right = sum(normal(v) in {normal(a) for a in accepted} for v, accepted in zip(response["values"], data["blanks"]))
        return round(right / len(data["blanks"]), 4)
    if kind == "match":  # teks kanan yang kembar dianggap sama
        right = sum(v is not None and data["pairs"][order[v]][1] == pair[1] for v, pair in zip(response["pairs"], data["pairs"]))
        return round(right / len(data["pairs"]), 4)
    if kind == "order":
        return float([data["words"][order[i]] for i in response["order"]] == data["words"])
    if kind == "essay" and not response["text"].strip():
        return 0.0
    return None


def hint(snap: dict) -> dict:
    """Bantuan saat latihan. Memakainya mengurangi Independence di DDA."""
    kind, data, order = snap["kind"], snap["data"], snap["order"]
    if kind == "multiple_choice":  # satu pilihan yang pasti salah (nomor di layar)
        return {"wrong": next(n for n, i in enumerate(order) if i != data["correct"])}
    if kind == "fill":
        return {"starts": [b[0][0] for b in data["blanks"]]}
    if kind == "match":
        return {"pair": [data["pairs"][0][0], data["pairs"][0][1]]}
    if kind == "order":
        return {"first": data["words"][0]}
    return {}
