"""SUB-02, SUB-05, SUB-06: langganan sekolah atau yayasan, pemakaian, dan tunggakan."""
import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import billing, clock
from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import Foundation, School
from ..models_billing import Invoice, Plan, Subscription
from ..rbac import ALL, Ctx, context, foundation_ids, usable_foundation, usable_school
from ..schemas_billing import NewSubscription, SubscriptionData
from ..stamps import stamps
from .common import change, flush_or, need, one, plain, platform

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])
SAVE = [Depends(require_csrf)]


def late_invoice(db: Session, sub: Subscription) -> Invoice | None:
    return db.scalar(select(Invoice).where(Invoice.subscription_id == sub.id, Invoice.status == "open")
                     .order_by(Invoice.due_on).limit(1))


def subscription_json(db: Session, ctx: Ctx, sub: Subscription, only: set | None = None):
    """only = sekolah yang boleh dilihat; rincian sekolah lain dan total gabungannya tidak ditampilkan."""
    holder = db.get(School, sub.school_id) if sub.school_id else db.get(Foundation, sub.foundation_id)
    use = billing.usage_now(db, sub)
    if only is not None and not (sub.foundation_id and sub.foundation_id in foundation_ids(ctx)):
        schools = [s for s in use["schools"] if uuid.UUID(s["id"]) in only]
        shared = bool(sub.foundation_id)
        use = {"schools": schools, "foundation_admins": 0, "total": sum(s["total"] for s in schools)}
    else:
        shared = False
    open_one = late_invoice(db, sub)
    late = (clock.today() - open_one.due_on).days if open_one else None
    return {"id": str(sub.id), "code": sub.code, "name": holder.name, "holder": "school" if sub.school_id else "foundation",
            "school_id": str(sub.school_id) if sub.school_id else None,
            "foundation_id": str(sub.foundation_id) if sub.foundation_id else None,
            "plan_id": str(sub.plan_id), "plan": sub.plan.name, "cycle": sub.cycle, "quota": billing.quota_of(sub),
            "own_quota": sub.quota, "students_paid_by": sub.students_paid_by, "started_on": sub.started_on,
            "ended_on": sub.ended_on, "status": sub.status, "usage": use,
            "shared": shared,  # tagihan digabung di yayasan
            "level": billing.level_for(late) if late is not None else "ok",
            "days_late": late, "owed": None if shared else sum(db.scalars(select(Invoice.total).where(
                Invoice.subscription_id == sub.id, Invoice.status == "open"))),
            **stamps(db, ctx, sub)}


@router.get("")
def list_subscriptions(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    schools = need(db, request, ctx, "subscription", "R", "list_subscriptions")
    if schools == ALL:
        return [subscription_json(db, ctx, s) for s in db.scalars(select(Subscription).order_by(Subscription.code))]
    mine = {}
    for school in db.scalars(select(School).where(School.id.in_(schools))):
        sub = billing.covering(db, school)
        if sub:
            mine[sub.id] = sub
    for sub in db.scalars(select(Subscription).where(Subscription.foundation_id.in_(foundation_ids(ctx)),
                                                     Subscription.status == "active")):
        mine[sub.id] = sub
    return [subscription_json(db, ctx, s, schools) for s in sorted(mine.values(), key=lambda s: s.code)]


@router.post("", status_code=201, dependencies=SAVE)
def create_subscription(data: NewSubscription, request: Request, ctx: Ctx = Depends(context),
                        db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "C", "create_subscription")
    plan = db.get(Plan, data.plan_id)
    if not plan or plan.status != "active":
        fail(422, "bad_plan")
    if not (usable_school(db, data.school_id) if data.school_id else usable_foundation(db, data.foundation_id)):
        fail(422, "inactive_org")
    values = data.model_dump()
    if data.cycle == "yearly":
        values["started_on"] = clock.month_start(data.started_on)  # tagihan selalu mulai tanggal 1
    row = Subscription(**values)
    db.add(row)
    flush_or(db, "subscription_exists")
    audit(db, request, "create_subscription", actor=ctx.user.id, target=row.id, school=row.school_id,
          detail={"after": plain({"plan": plan.code, "cycle": row.cycle, "started_on": row.started_on,
                                  "students_paid_by": row.students_paid_by, "quota": row.quota})})
    db.commit()
    return subscription_json(db, ctx, row)


@router.patch("/{subscription_id}", dependencies=SAVE)
def update_subscription(subscription_id: uuid.UUID, data: SubscriptionData, request: Request,
                        ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Upgrade, downgrade, tambah kuota, ganti siklus. Berlaku untuk tagihan yang terbit berikutnya."""
    platform(db, request, ctx, "subscription", "U", "update_subscription", subscription_id)
    row = one(db, request, ctx, Subscription, subscription_id, "update_subscription")
    if row.status != "active":
        fail(409, "subscription_ended")
    plan = db.get(Plan, data.plan_id)
    if not plan or (plan.status != "active" and plan.id != row.plan_id):
        fail(422, "bad_plan")
    quota = data.quota if data.quota is not None else plan.quota
    if quota is not None and quota < billing.usage_now(db, row)["total"]:
        fail(409, "quota_below_usage")
    change(db, request, ctx, row, data.model_dump(), "update_subscription", school=row.school_id)
    db.flush()
    db.refresh(row)
    result = subscription_json(db, ctx, row)
    db.commit()
    return result


@router.post("/{subscription_id}/end", dependencies=SAVE)
def end_subscription(subscription_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context),
                     db: Session = Depends(get_db)):
    """Berhenti berlangganan mulai besok; hari ini masih ditagih. Data sekolah tidak dihapus."""
    platform(db, request, ctx, "subscription", "U", "end_subscription", subscription_id)
    row = one(db, request, ctx, Subscription, subscription_id, "end_subscription")
    if row.status != "active":
        fail(409, "subscription_ended")
    change(db, request, ctx, row, {"status": "ended", "ended_on": max(clock.today(), row.started_on)},
           "end_subscription", school=row.school_id)
    db.commit()
    return subscription_json(db, ctx, row)
