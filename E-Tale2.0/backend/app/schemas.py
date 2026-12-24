import re
import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from . import config
from .models_billing import SKILLS

Identifier = Field(min_length=3, max_length=254)
NewPassword = Field(min_length=config.PASSWORD_MIN, max_length=config.PASSWORD_MAX)


class Login(BaseModel):
    identifier: str = Identifier
    password: str = Field(min_length=1, max_length=config.PASSWORD_MAX)


class MfaCode(BaseModel):
    code: str = Field(min_length=6, max_length=20)


class ResetRequest(BaseModel):
    email: str = Identifier


class CodeReset(BaseModel):
    identifier: str = Identifier
    code: str = Field(min_length=6, max_length=6)
    new_password: str = NewPassword


class ResetConfirm(BaseModel):
    new_password: str = NewPassword
    token: str | None = Field(default=None, max_length=200)
    identifier: str | None = Field(default=None, max_length=254)
    code: str | None = Field(default=None, max_length=6)


class ChangePassword(BaseModel):
    current_password: str = Field(min_length=1, max_length=config.PASSWORD_MAX)
    new_password: str = NewPassword


OrgName = Field(min_length=3, max_length=120)
OrgCode = Field(min_length=2, max_length=30, pattern=r"^[A-Za-z0-9-]+$")
Status = Literal["active", "inactive"]


class SwitchSchool(BaseModel):
    school_id: uuid.UUID


EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
PhoneText = Field(default=None, pattern=r"^\+?[0-9() -]{6,20}$")


class Blankable(BaseModel):
    """Isian kosong dari form disimpan sebagai tidak ada."""
    @field_validator("*", mode="before")
    @classmethod
    def blank_is_empty(cls, value):
        return (value.strip() or None) if isinstance(value, str) else value


class NewOrg(BaseModel):
    name: str = OrgName
    code: str = OrgCode


class FoundationProfile(Blankable):
    full_name: str | None = Field(default=None, max_length=120)
    phone: str | None = PhoneText
    email: str | None = Field(default=None, max_length=254, pattern=EMAIL)
    address: str | None = Field(default=None, max_length=255)


class NewFoundation(NewOrg, FoundationProfile):
    pass


class SchoolProfile(Blankable):
    npsn: str | None = Field(default=None, pattern=r"^\d{8}$")
    level: str | None = Field(default=None, max_length=10)  # kode master jenjang, atau Terpadu/Lainnya
    ownership: Literal["negeri", "swasta"] | None = None
    accreditation: Literal["A", "B", "C", "Belum"] | None = None
    permit_number: str | None = Field(default=None, max_length=100)
    permit_date: date | None = None
    address: str | None = Field(default=None, max_length=255)
    village: str | None = Field(default=None, max_length=80)
    district: str | None = Field(default=None, max_length=80)
    city: str | None = Field(default=None, max_length=80)
    province: str | None = Field(default=None, max_length=80)
    postal_code: str | None = Field(default=None, pattern=r"^\d{5}$")
    phone: str | None = PhoneText
    email: str | None = Field(default=None, max_length=254, pattern=EMAIL)
    website: str | None = Field(default=None, max_length=200)
    principal_name: str | None = Field(default=None, max_length=120)
    contact_name: str | None = Field(default=None, max_length=120)
    contact_phone: str | None = PhoneText
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")

    @field_validator("website")
    @classmethod
    def web_address(cls, value):
        """Hanya http(s), karena ditampilkan sebagai tautan."""
        if value is None:
            return None
        url = value if "://" in value else f"https://{value}"
        if not re.fullmatch(r"https?://[^\s/@]+\.[^\s/@]+(/\S*)?", url, re.IGNORECASE):
            raise ValueError("website")
        return url


class NewSchool(NewOrg, SchoolProfile):
    foundation_id: uuid.UUID | None = None


class OrgUpdate(BaseModel):
    model_config = {"extra": "forbid"}  # kode tidak bisa diubah lewat sini
    name: str | None = Field(default=None, min_length=3, max_length=120)
    status: Status | None = None


class FoundationUpdate(OrgUpdate, FoundationProfile):
    pass


# Alamat yang dipakai sistem sendiri, tidak boleh menjadi alamat sekolah.
RESERVED = {"www", "api", "app", "admin", "mail", "smtp", "ftp", "static", "cdn", "etale", "e-tale", "login", "status",
            "support", "help", "staging", "test", "dev", "localhost"}


class SchoolUpdate(OrgUpdate, SchoolProfile):
    foundation_id: uuid.UUID | None = None  # hanya Super Admin, lihat assign_foundation
    subdomain: str | None = Field(default=None, pattern=r"^[a-z0-9](?:[a-z0-9-]{1,38})[a-z0-9]$")

    @field_validator("subdomain")
    @classmethod
    def not_reserved(cls, value):
        if value in RESERVED:
            raise ValueError("subdomain")
        return value


class SettingsUpdate(BaseModel):
    model_config = {"extra": "forbid"}
    teacher_materials: bool | None = None
    assessment_repeats: int | None = Field(default=None, ge=1, le=10)
    selling: Literal["package", "skill"] | None = None
    shared_teacher: Literal["each", "once"] | None = None
    fee_cycle: Literal["monthly", "yearly"] | None = None
    fee_skills: str | None = Field(default=None, max_length=80)

    @field_validator("fee_skills")
    @classmethod
    def known_skills(cls, value):
        """Dipisah koma, tanpa pengulangan, urutannya tetap."""
        if value is None:
            return None
        wanted = {s for s in value.split(",") if s}
        if not wanted <= set(SKILLS):
            raise ValueError("fee_skills")
        return ",".join(s for s in SKILLS if s in wanted)


class LevelData(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    grade_from: int | None = Field(default=None, ge=1, le=12)
    grade_to: int | None = Field(default=None, ge=1, le=12)

    @model_validator(mode="after")
    def range_ok(self):
        a, b = self.grade_from, self.grade_to
        if (a is None) != (b is None) or (a is not None and a > b):
            raise ValueError("grade_range")
        return self


class NewLevel(LevelData):
    code: str = Field(min_length=1, max_length=10, pattern=r"^[A-Za-z0-9-]+$")


class LevelStatus(BaseModel):
    status: Status


class RejectInput(BaseModel):
    reason: str = Field(min_length=3, max_length=255)

    @field_validator("reason")
    @classmethod
    def not_blank(cls, value):
        value = value.strip()
        if len(value) < 3:
            raise ValueError("reason")
        return value


class NewFoundationTransfer(BaseModel):
    school_id: uuid.UUID
    to_code: str = Field(min_length=2, max_length=30)
    note: str | None = Field(default=None, max_length=255)


class StudentProfileData(BaseModel):
    model_config = {"extra": "forbid"}
    nisn: str | None = Field(default=None, pattern=r"^\d{10}$")
    gender: Literal["L", "P"] | None = None
    birth_date: date | None = None
    toefl_type: Literal["ITP", "iBT", "Junior", "Primary"] | None = None
    toefl_score: float | None = Field(default=None, ge=0, le=990)
    toefl_date: date | None = None

    @field_validator("*", mode="before")
    @classmethod
    def blank_is_empty(cls, value):
        return (value.strip() or None) if isinstance(value, str) else value

    @field_validator("birth_date", "toefl_date")
    @classmethod
    def not_future(cls, value):
        if value and not date(1900, 1, 1) <= value <= date.today():
            raise ValueError("date")
        return value


RoleName = Literal["foundation", "school_admin", "principal", "teacher", "student", "parent", "material_creator"]
Limit = Literal["school_admin", "teacher", "student", "parent"]


class RoleGrant(BaseModel):
    role: RoleName
    school_id: uuid.UUID | None = None
    foundation_id: uuid.UUID | None = None
    limits: list[Limit] | None = None


class NewUser(RoleGrant):
    name: str = Field(min_length=2, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=20)


class UserUpdate(BaseModel):
    model_config = {"extra": "forbid"}
    name: str | None = Field(default=None, min_length=2, max_length=120)
    status: Status | None = None


class Transfer(BaseModel):
    school_id: uuid.UUID


class Link(BaseModel):
    student_id: uuid.UUID


class ConsentInput(BaseModel):
    granted: bool


class NewClass(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    level_id: uuid.UUID
    grade: int | None = Field(default=None, ge=1, le=12)  # kosong untuk jenjang tanpa grade


class ClassUpdate(NewClass):
    pass


class Move(BaseModel):
    from_id: uuid.UUID
    to_id: uuid.UUID | None = None  # kosong = lulus atau keluar dari kelas
    student_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


class Promotion(BaseModel):
    moves: list[Move] = Field(min_length=1, max_length=100)


class Member(BaseModel):
    user_id: uuid.UUID
    kind: Literal["student", "teacher"]
