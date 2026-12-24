"""MKT-01: Pembuat Materi mengisi profil, Super Admin menyetujui. Akunnya gratis dan tidak ditagih."""
import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import User, UserRole
from ..models_content import CreatorProfile, Material
from ..rbac import Ctx, context, deny
from ..schemas_billing import ReasonInput
from ..schemas_content import CreatorData
from ..stamps import stamps
from .common import change, platform

router = APIRouter(prefix="/creators", tags=["creators"])
SAVE = [Depends(require_csrf)]
IDENTITY = ("display_name", "kind")  # yang diperiksa Super Admin; mengganti rekening tidak perlu persetujuan ulang


def creator_json(db: Session, ctx: Ctx, user: User, row: CreatorProfile | None):
    return {"id": str(user.id), "code": user.code, "account": user.status, "name": row.display_name if row else "–",
            **{f: getattr(row, f) if row else None for f in CreatorProfile.FIELDS},
            "status": row.status if row else "empty", "reject_reason": row.reject_reason if row else None,
            "materials": db.scalar(select(func.count()).select_from(Material).where(Material.creator_id == user.id)),
            **(stamps(db, ctx, row or user))}


@router.get("")
def list_creators(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "approval", "A", "list_creators")
    rows = db.execute(select(User, CreatorProfile).outerjoin(CreatorProfile, CreatorProfile.user_id == User.id)
                      .where(User.id.in_(select(UserRole.user_id).where(UserRole.role == "material_creator")))
                      .order_by(User.code))
    return [creator_json(db, ctx, u, p) for u, p in rows]


@router.get("/me")
def my_profile(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if not ctx.has("material_creator"):
        deny(db, request, ctx, "read_creator")
    return creator_json(db, ctx, ctx.user, db.get(CreatorProfile, ctx.user.id))


@router.patch("/me", dependencies=SAVE)
def save_profile(data: CreatorData, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if not ctx.has("material_creator"):
        deny(db, request, ctx, "update_creator")
    row = db.get(CreatorProfile, ctx.user.id, with_for_update=True)
    values = data.model_dump()
    if not row:
        row = CreatorProfile(user_id=ctx.user.id, **values)
        db.add(row)
        changed = set(values)
    else:
        changed = {k for k, v in values.items() if getattr(row, k) != v}
        for key in changed:
            setattr(row, key, values[key])
        if row.status == "rejected" or changed & set(IDENTITY):
            row.status, row.reject_reason = "pending", None
    if changed:  # nomor rekening tidak ditulis ke log
        audit(db, request, "update_creator", actor=ctx.user.id, target=ctx.user.id,
              detail={"after": {"fields": ", ".join(sorted(changed))}})
    db.commit()
    return creator_json(db, ctx, ctx.user, row)


def decide(db: Session, request: Request, ctx: Ctx, user_id: uuid.UUID, status: str, reason: str | None):
    action = f"{'approve' if status == 'approved' else 'reject'}_creator"
    platform(db, request, ctx, "approval", "A", action, user_id)
    row = db.get(CreatorProfile, user_id, with_for_update=True)
    if not row:
        fail(409, "creator_empty")
    if row.status == status:
        fail(409, "already_decided")
    change(db, request, ctx, row, {"status": status, "reject_reason": reason}, action)
    db.commit()
    return creator_json(db, ctx, db.get(User, user_id), row)


@router.post("/{user_id}/approve", dependencies=SAVE)
def approve(user_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    return decide(db, request, ctx, user_id, "approved", None)


@router.post("/{user_id}/reject", dependencies=SAVE)
def reject(user_id: uuid.UUID, data: ReasonInput, request: Request, ctx: Ctx = Depends(context),
           db: Session = Depends(get_db)):
    """Juga dipakai untuk mencabut persetujuan. Materi yang sudah terbit tetap berjalan."""
    return decide(db, request, ctx, user_id, "rejected", data.reason.strip())
