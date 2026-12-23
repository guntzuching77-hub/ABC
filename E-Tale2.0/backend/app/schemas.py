import re
import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from . import config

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


class NewFoundation(BaseModel):
    name: str = OrgName
    code: str = OrgCode


PhoneText = Field(default=None, pattern=r"^\+?[0-9() -]{6,20}$")


class SchoolProfile(BaseModel):
    npsn: str | None = Field(default=None, pattern=r"^\d{8}$")
    level: Literal["TK", "SD", "SMP", "SMA", "SMK", "Terpadu", "Lainnya"] | None = None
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
    email: str | None = Field(default=None, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    website: str | None = Field(default=None, max_length=200)
    principal_name: str | None = Field(default=None, max_length=120)
    contact_name: str | None = Field(default=None, max_length=120)
    contact_phone: str | None = PhoneText

    @field_validator("*", mode="before")
    @classmethod
    def blank_is_empty(cls, value):
        return (value.strip() or None) if isinstance(value, str) else value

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


class NewSchool(NewFoundation, SchoolProfile):
    foundation_id: uuid.UUID | None = None


class OrgUpdate(BaseModel):
    model_config = {"extra": "forbid"}  # kode dan yayasan tidak bisa diubah lewat sini
    name: str | None = Field(default=None, min_length=3, max_length=120)
    status: Status | None = None


class SchoolUpdate(OrgUpdate, SchoolProfile):
    pass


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
    grade: int = Field(ge=1, le=12)


class ClassUpdate(NewClass):
    pass


class Member(BaseModel):
    user_id: uuid.UUID
    kind: Literal["student", "teacher"]
