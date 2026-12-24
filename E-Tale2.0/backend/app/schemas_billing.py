import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .models_billing import SKILLS
from .schemas import Blankable, OrgCode, Status

Cycle = Literal["monthly", "yearly"]
Rupiah = Field(ge=0, le=100_000_000_000)
Reason = Field(min_length=3, max_length=255)


class Strict(Blankable):
    model_config = {"extra": "forbid"}


class PlanData(Strict):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    quota: int | None = Field(default=None, ge=1, le=1_000_000)


class NewPlan(PlanData):
    code: str = OrgCode


class StatusInput(BaseModel):
    status: Status


class NewRate(Strict):
    kind: Literal["subscription", "learning"]
    plan_id: uuid.UUID | None = None
    item: Literal["complete", *SKILLS] | None = None
    cycle: Cycle
    area: str | None = Field(default=None, max_length=80)
    level: str | None = Field(default=None, max_length=10)
    min_count: int = Field(default=1, ge=1, le=1_000_000)
    price: int = Rupiah
    valid_from: date
    valid_to: date | None = None

    @model_validator(mode="after")
    def fits_kind(self):
        if (self.kind == "subscription") != (self.plan_id is not None) or (self.kind == "learning") != (self.item is not None):
            raise ValueError("kind")
        if self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("valid_to")
        return self


class EndRate(BaseModel):
    valid_to: date


class PromoData(Strict):
    name: str = Field(min_length=2, max_length=120)
    applies_to: Literal["subscription", "learning"]
    kind: Literal["percent", "amount", "months"]
    value: int = Field(ge=1, le=100_000_000_000)
    cycle: Cycle | None = None
    area: str | None = Field(default=None, max_length=80)
    level: str | None = Field(default=None, max_length=10)
    valid_from: date
    valid_to: date

    @model_validator(mode="after")
    def sensible(self):
        if self.valid_to < self.valid_from:
            raise ValueError("valid_to")
        if self.kind == "percent" and self.value > 100:
            raise ValueError("value")
        if self.kind == "months" and (self.cycle != "yearly" or self.value > 12):
            raise ValueError("cycle")
        return self


class NewPromo(PromoData):
    code: str = OrgCode


class BillingSettingsData(Strict):
    bank_name: str | None = Field(default=None, max_length=80)
    bank_account: str | None = Field(default=None, max_length=40, pattern=r"^[0-9 .-]+$")
    bank_holder: str | None = Field(default=None, max_length=120)
    due_days: int = Field(ge=1, le=90)


class SubscriptionData(Strict):
    plan_id: uuid.UUID
    cycle: Cycle
    quota: int | None = Field(default=None, ge=1, le=1_000_000)
    students_paid_by: Literal["holder", "parent"]


class NewSubscription(SubscriptionData):
    school_id: uuid.UUID | None = None
    foundation_id: uuid.UUID | None = None
    started_on: date

    @model_validator(mode="after")
    def one_holder(self):
        if (self.school_id is None) == (self.foundation_id is None):
            raise ValueError("school_id")
        return self


class RunBilling(BaseModel):
    month: str = Field(pattern=r"^20\d\d-(0[1-9]|1[0-2])$")
    preview: bool = False


class NewDue(BaseModel):
    due_on: date


class ReasonInput(BaseModel):
    reason: str = Reason


class NewPayment(Strict):
    amount: int = Field(ge=1, le=100_000_000_000)
    paid_on: date
    reference: str | None = Field(default=None, max_length=120)


class NewCommission(BaseModel):
    kind: Literal["learning", "material"]
    system_pct: int = Field(ge=0, le=100)
    school_pct: int = Field(ge=0, le=100)
    valid_from: date

    @model_validator(mode="after")
    def adds_up(self):
        total = self.system_pct + self.school_pct
        if total > 100 or (self.kind == "learning" and total != 100):
            raise ValueError("system_pct")
        return self


class NewPayout(BaseModel):
    party: Literal["school", "creator"]
    party_id: uuid.UUID


class PayoutPaid(Strict):
    paid_on: date
    reference: str = Field(min_length=2, max_length=120)
