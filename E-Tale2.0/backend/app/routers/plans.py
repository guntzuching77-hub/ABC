"""SUB-01 dan FEE-01: paket, tarif, promo, rekening. Hanya Super Admin."""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import clock
from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import EducationLevel
from ..models_billing import BillingSettings, Invoice, Plan, PriceRate, Promo, Subscription
from ..rbac import Ctx, context
from ..schemas_billing import BillingSettingsData, EndRate, NewPlan, NewPromo, NewRate, PlanData, PromoData, StatusInput
from ..stamps import stamps
from .common import change, flush_or, one, plain, platform

router = APIRouter(tags=["plans"])
SAVE = [Depends(require_csrf)]
RATE_FIELDS = ("kind", "item", "cycle", "area", "level", "min_count", "price", "valid_from", "valid_to")
PROMO_FIELDS = ("code", "name", "applies_to", "kind", "value", "cycle", "area", "level", "valid_from", "valid_to", "status")


def known_level(db: Session, code: str | None):
    if code and code not in ("Terpadu", "Lainnya") and not db.scalar(select(EducationLevel.id).where(EducationLevel.code == code)):
        fail(422, "bad_level")


def plan_json(db: Session, ctx: Ctx, row: Plan):
    used = db.scalar(select(Subscription.id).where(Subscription.plan_id == row.id).limit(1)) or db.scalar(
        select(PriceRate.id).where(PriceRate.plan_id == row.id).limit(1))
    return {"id": str(row.id), "code": row.code, "name": row.name, "description": row.description, "quota": row.quota,
            "status": row.status, "in_use": bool(used), **stamps(db, ctx, row)}


@router.get("/plans")
def list_plans(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "R", "list_plans")
    return [plan_json(db, ctx, r) for r in db.scalars(select(Plan).order_by(Plan.code))]


@router.post("/plans", status_code=201, dependencies=SAVE)
def create_plan(data: NewPlan, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "C", "create_plan")
    row = Plan(**{**data.model_dump(), "code": data.code.upper()})
    db.add(row)
    flush_or(db, "code_taken")
    audit(db, request, "create_plan", actor=ctx.user.id, target=row.id, detail={"after": {"code": row.code}})
    db.commit()
    return plan_json(db, ctx, row)


@router.patch("/plans/{plan_id}", dependencies=SAVE)
def update_plan(plan_id: uuid.UUID, data: PlanData, request: Request, ctx: Ctx = Depends(context),
                db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "U", "update_plan", plan_id)
    row = one(db, request, ctx, Plan, plan_id, "update_plan")
    change(db, request, ctx, row, data.model_dump(), "update_plan")
    db.commit()
    return plan_json(db, ctx, row)


@router.post("/plans/{plan_id}/status", dependencies=SAVE)
def plan_status(plan_id: uuid.UUID, data: StatusInput, request: Request, ctx: Ctx = Depends(context),
                db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "U", "update_plan", plan_id)
    row = one(db, request, ctx, Plan, plan_id, "update_plan")
    change(db, request, ctx, row, {"status": data.status}, "update_plan")
    db.commit()
    return plan_json(db, ctx, row)


@router.delete("/plans/{plan_id}", status_code=204, dependencies=SAVE)
def delete_plan(plan_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "D", "delete_plan", plan_id)
    row = one(db, request, ctx, Plan, plan_id, "delete_plan")
    audit(db, request, "delete_plan", actor=ctx.user.id, target=row.id, detail={"before": {"code": row.code}})
    db.delete(row)
    flush_or(db, "in_use")
    db.commit()


# --- Tarif: tidak ditimpa, supaya riwayat harga tetap ada ---
def rate_json(db: Session, ctx: Ctx, row: PriceRate):
    today = clock.today()
    state = "future" if row.valid_from > today else "ended" if row.valid_to and row.valid_to < today else "active"
    return {"id": str(row.id), "plan_id": str(row.plan_id) if row.plan_id else None, "state": state,
            **{f: getattr(row, f) for f in RATE_FIELDS}, **stamps(db, ctx, row)}


@router.get("/rates")
def list_rates(kind: Literal["subscription", "learning"], request: Request, ctx: Ctx = Depends(context),
               db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "R", "list_rates")
    return [rate_json(db, ctx, r) for r in db.scalars(select(PriceRate).where(PriceRate.kind == kind).order_by(
        PriceRate.cycle, PriceRate.item, PriceRate.area.nulls_first(), PriceRate.level.nulls_first(),
        PriceRate.min_count, PriceRate.valid_from.desc()))]


@router.post("/rates", status_code=201, dependencies=SAVE)
def create_rate(data: NewRate, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "C", "create_rate")
    known_level(db, data.level)
    if data.plan_id and not db.get(Plan, data.plan_id):
        fail(422, "invalid_input")
    same = [getattr(PriceRate, f) == getattr(data, f) if getattr(data, f) is not None else getattr(PriceRate, f).is_(None)
            for f in ("kind", "plan_id", "item", "cycle", "area", "level", "min_count")]
    if db.scalar(select(PriceRate.id).where(*same, PriceRate.valid_from == data.valid_from)):
        fail(409, "rate_exists")
    row = PriceRate(**data.model_dump())
    db.add(row)
    db.flush()
    audit(db, request, "create_rate", actor=ctx.user.id, target=row.id, detail={"after": plain(data.model_dump(exclude_none=True))})
    db.commit()
    return rate_json(db, ctx, row)


@router.post("/rates/{rate_id}/end", dependencies=SAVE)
def end_rate(rate_id: uuid.UUID, data: EndRate, request: Request, ctx: Ctx = Depends(context),
             db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "U", "update_rate", rate_id)
    row = one(db, request, ctx, PriceRate, rate_id, "update_rate")
    if data.valid_to < row.valid_from:
        fail(422, "invalid_input")
    change(db, request, ctx, row, {"valid_to": data.valid_to}, "update_rate")
    db.commit()
    return rate_json(db, ctx, row)


@router.delete("/rates/{rate_id}", status_code=204, dependencies=SAVE)
def delete_rate(rate_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Hanya tarif yang belum mulai berlaku, misalnya salah ketik. Selain itu: akhiri."""
    platform(db, request, ctx, "subscription", "D", "delete_rate", rate_id)
    row = one(db, request, ctx, PriceRate, rate_id, "delete_rate")
    if row.valid_from <= clock.today():
        fail(409, "rate_running")
    audit(db, request, "delete_rate", actor=ctx.user.id, target=row.id, detail={"before": {"price": row.price}})
    db.delete(row)
    db.commit()


# --- Promo ---
def promo_json(db: Session, ctx: Ctx, row: Promo):
    used = db.scalar(select(Invoice.id).where(Invoice.promo_id == row.id).limit(1))
    return {"id": str(row.id), **{f: getattr(row, f) for f in PROMO_FIELDS}, "in_use": bool(used), **stamps(db, ctx, row)}


@router.get("/promos")
def list_promos(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "R", "list_promos")
    return [promo_json(db, ctx, r) for r in db.scalars(select(Promo).order_by(Promo.code))]


@router.post("/promos", status_code=201, dependencies=SAVE)
def create_promo(data: NewPromo, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "C", "create_promo")
    known_level(db, data.level)
    row = Promo(**{**data.model_dump(), "code": data.code.upper()})
    db.add(row)
    flush_or(db, "code_taken")
    audit(db, request, "create_promo", actor=ctx.user.id, target=row.id, detail={"after": plain(data.model_dump(exclude_none=True))})
    db.commit()
    return promo_json(db, ctx, row)


@router.patch("/promos/{promo_id}", dependencies=SAVE)
def update_promo(promo_id: uuid.UUID, data: PromoData, request: Request, ctx: Ctx = Depends(context),
                 db: Session = Depends(get_db)):
    """Tagihan yang sudah terbit menyimpan potongannya sendiri, jadi tidak ikut berubah."""
    platform(db, request, ctx, "subscription", "U", "update_promo", promo_id)
    known_level(db, data.level)
    row = one(db, request, ctx, Promo, promo_id, "update_promo")
    change(db, request, ctx, row, data.model_dump(), "update_promo")
    db.commit()
    return promo_json(db, ctx, row)


@router.post("/promos/{promo_id}/status", dependencies=SAVE)
def promo_status(promo_id: uuid.UUID, data: StatusInput, request: Request, ctx: Ctx = Depends(context),
                 db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "U", "update_promo", promo_id)
    row = one(db, request, ctx, Promo, promo_id, "update_promo")
    change(db, request, ctx, row, {"status": data.status}, "update_promo")
    db.commit()
    return promo_json(db, ctx, row)


@router.delete("/promos/{promo_id}", status_code=204, dependencies=SAVE)
def delete_promo(promo_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "D", "delete_promo", promo_id)
    row = one(db, request, ctx, Promo, promo_id, "delete_promo")
    audit(db, request, "delete_promo", actor=ctx.user.id, target=row.id, detail={"before": {"code": row.code}})
    db.delete(row)
    flush_or(db, "in_use")
    db.commit()


# --- Rekening dan jatuh tempo ---
def bank(db: Session) -> dict:
    row = db.get(BillingSettings, 1) or BillingSettings(due_days=14)
    return {f: getattr(row, f) for f in BillingSettings.FIELDS}


@router.get("/billing/settings")
def get_billing_settings(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "R", "read_billing_settings")
    return bank(db)


@router.patch("/billing/settings", dependencies=SAVE)
def update_billing_settings(data: BillingSettingsData, request: Request, ctx: Ctx = Depends(context),
                            db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "U", "update_billing_settings")
    row = db.get(BillingSettings, 1, with_for_update=True)
    if not row:
        row = BillingSettings(id=1, due_days=14)
        db.add(row)
        flush_or(db, "invalid_input")
    change(db, request, ctx, row, data.model_dump(), "update_billing_settings")
    db.commit()
    return bank(db)
