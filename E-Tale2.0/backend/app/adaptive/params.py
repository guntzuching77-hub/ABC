"""ADP-04, RUB-01: bentuk parameter, nilai pilot (PRD 7.10), dan bagian yang belum ditentukan PRD."""
from pydantic import BaseModel, Field, model_validator

LEVELS = (1, 10)
STEPS = (0, 25, 50, 75, 100)


class Part(BaseModel):
    model_config = {"extra": "forbid"}


class Dda(Part):
    window: int = Field(10, ge=2, le=50)
    min_answers: int = Field(8, ge=2, le=50)
    up: float = Field(80, ge=0, le=100)
    down: float = Field(50, ge=0, le=100)
    step: int = Field(1, ge=1, le=3)
    w_accuracy: float = Field(0.6, ge=0, le=1)
    w_independence: float = Field(0.2, ge=0, le=1)
    w_consistency: float = Field(0.2, ge=0, le=1)

    @model_validator(mode="after")
    def ok(self):
        if self.down >= self.up or self.min_answers > self.window:
            raise ValueError("dda")
        if abs(self.w_accuracy + self.w_independence + self.w_consistency - 1) > 1e-6:
            raise ValueError("weights")
        return self


class Placement(Part):
    start: int = Field(5, ge=1, le=10)
    up: float = Field(80, ge=0, le=100)
    down: float = Field(40, ge=0, le=100)
    max_moves: int = Field(3, ge=0, le=9)
    block: int = Field(5, ge=1, le=30)  # jumlah soal sebelum level dinilai

    @model_validator(mode="after")
    def ok(self):
        if self.down >= self.up:
            raise ValueError("placement")
        return self


class Stopping(Part):
    min_items: int = Field(15, ge=1, le=100)
    max_items: int = Field(30, ge=1, le=100)
    manual_weight: int = Field(5, ge=1, le=20)  # satu essay atau rekaman setara berapa soal
    hours: int = Field(24, ge=1, le=168)        # assessment adaptif yang ditinggal ditutup setelah ini

    @model_validator(mode="after")
    def ok(self):
        if self.min_items > self.max_items:
            raise ValueError("stopping")
        return self


class Mastery(Part):
    score: float = Field(100, ge=0, le=100)
    min_items: int = Field(10, ge=1, le=100)
    retention: float = Field(80, ge=0, le=100)          # di bawah ini, Mastered perlu ditinjau
    retention_items: int = Field(5, ge=1, le=100)
    struggle: float = Field(50, ge=0, le=100)           # di bawah ini dihitung kesulitan
    struggle_times: int = Field(2, ge=1, le=10)


class Srs(Part):
    deadline_days: int = Field(14, ge=1, le=90)
    reminders: list[int] = Field([7, 3, 1], max_length=6)
    reschedules: int = Field(1, ge=0, le=5)
    inactive_days: int = Field(7, ge=1, le=60)


class Zpd(Part):
    below: int = Field(1, ge=0, le=9)
    above: int = Field(1, ge=0, le=9)
    w_ability: float = Field(0.4, ge=0, le=1)
    w_prerequisite: float = Field(0.1, ge=0, le=1)
    w_objective: float = Field(0.2, ge=0, le=1)
    w_challenge: float = Field(0.2, ge=0, le=1)
    w_content: float = Field(0.1, ge=0, le=1)


class Practice(Part):
    items: int = Field(10, ge=1, le=30)


class Scoring(Part):
    teacher_confirms: bool = True             # nilai otomatis baru berlaku setelah guru mengesahkan
    min_grade: int = Field(7, ge=1, le=12)    # kelas di bawah ini dinilai guru saja
    max_gap: float = Field(10, ge=0, le=100)  # selisih rata-rata yang disepakati dengan ahli (RUB-04)
    min_samples: int = Field(100, ge=1, le=10_000)


class Engine(Part):
    dda: Dda = Dda()
    placement: Placement = Placement()
    stopping: Stopping = Stopping()
    mastery: Mastery = Mastery()
    srs: Srs = Srs()
    zpd: Zpd = Zpd()
    practice: Practice = Practice()
    scoring: Scoring = Scoring()


# Tidak ada angkanya di PRD: nilai contoh yang harus ditentukan ahli saat kalibrasi (PRD 7.14).
TBD = ("placement.block", "stopping.manual_weight", "stopping.hours", "mastery.retention", "mastery.retention_items",
       "mastery.struggle", "mastery.struggle_times", "srs.inactive_days", "zpd.below", "zpd.above", "zpd.w_ability",
       "zpd.w_prerequisite", "zpd.w_objective", "zpd.w_challenge", "zpd.w_content", "practice.items",
       "scoring.teacher_confirms", "scoring.min_grade", "scoring.max_gap", "scoring.min_samples")


class Dimension(Part):
    key: str = Field(pattern=r"^[a-z_]{2,30}$")
    name: str = Field(min_length=2, max_length=60)
    name_en: str = Field(min_length=2, max_length=60)
    weight: int = Field(ge=1, le=100)


class Rubric(Part):
    dimensions: list[Dimension] = Field(min_length=1, max_length=10)
    descriptors: dict[str, str] = Field(description="{nilai: arti}")

    @model_validator(mode="after")
    def ok(self):
        if sum(d.weight for d in self.dimensions) != 100 or len({d.key for d in self.dimensions}) != len(self.dimensions):
            raise ValueError("weights")
        if set(self.descriptors) != {str(s) for s in STEPS} or not all(v.strip() for v in self.descriptors.values()):
            raise ValueError("descriptors")
        return self


# Contoh umum; descriptor per dimensi dan level disusun ahli (PRD 7.13).
DESCRIPTORS = {"0": "Tidak ada jawaban, atau tidak dapat dinilai", "25": "Sangat terbatas, maknanya sulit dipahami",
               "50": "Sebagian tepat, sering salah tetapi masih bisa dipahami", "75": "Baik, hanya sedikit kesalahan",
               "100": "Sangat baik dan konsisten untuk level ini"}


def _rubric(*rows):
    return {"dimensions": [dict(zip(("key", "name", "name_en", "weight"), r)) for r in rows], "descriptors": DESCRIPTORS}


DEFAULTS = {
    "engine": Engine().model_dump(),
    "speaking": _rubric(("pronunciation", "Pengucapan", "Pronunciation", 25), ("fluency", "Kelancaran", "Fluency", 25),
                        ("vocabulary", "Kosakata", "Vocabulary", 20), ("grammar", "Tata bahasa", "Grammar", 15),
                        ("task", "Penyelesaian tugas", "Task completion", 15)),
    "writing": _rubric(("task", "Isi tugas", "Task achievement", 30), ("organization", "Susunan", "Organization", 25),
                       ("vocabulary", "Kosakata", "Vocabulary", 20), ("grammar", "Tata bahasa", "Grammar", 20),
                       ("mechanics", "Ejaan dan tanda baca", "Spelling and punctuation", 5)),
}


def checked(kind: str, values: dict) -> dict:
    """Nilai lengkap yang sudah diperiksa; ValueError bila tidak masuk akal."""
    return (Engine if kind == "engine" else Rubric)(**values).model_dump()


def total(rubric: dict, dimensions: dict) -> float:
    """Nilai akhir rubric: rata-rata berbobot dari nilai tiap dimensi."""
    return round(sum(d["weight"] * dimensions[d["key"]]["score"] for d in rubric["dimensions"]) / 100, 2)
