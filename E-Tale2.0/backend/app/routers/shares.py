"""MAT-05: berbagi materi sekolah tanpa lisensi, setelah yayasan pemberi dan penerima setuju."""
import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import Foundation, School, now
from ..models_content import Material, MaterialShare, MaterialVersion
from ..rbac import Ctx, context, deny, foundation_ids, foundation_schools, usable_school
from ..schemas_billing import ReasonInput
from ..schemas_content import NewShare
from ..stamps import stamps
from .common import change, flush_or

router = APIRouter(prefix="/shares", tags=["shares"])
SAVE = [Depends(require_csrf)]


def represents(ctx: Ctx, school: School) -> bool:
    """Yayasannya. Sekolah berdiri sendiri diwakili kepala sekolahnya."""
    if school.foundation_id:
        return school.foundation_id in foundation_ids(ctx)
    return ctx.has("principal") and ctx.school_id == school.id


def sides(db: Session, ctx: Ctx, row: MaterialShare) -> set[str]:
    giver = db.get(School, db.get(Material, row.material_id).school_id)
    taker = db.get(School, row.to_school_id)
    return {name for name, school in (("from", giver), ("to", taker)) if represents(ctx, school)}


def share_json(db: Session, ctx: Ctx, row: MaterialShare):
    material = db.get(Material, row.material_id)
    giver, taker = db.get(School, material.school_id), db.get(School, row.to_school_id)
    mine = sides(db, ctx, row)

    def org(school):
        return db.get(Foundation, school.foundation_id).name if school.foundation_id else None

    waiting = {s for s in mine if getattr(row, f"{s}_at") is None} if row.status == "pending" else set()
    return {"id": str(row.id), "material_id": str(material.id), "code": material.code, "name": db.get(MaterialVersion, material.live_id).title,
            "from_school": giver.name, "from_foundation": org(giver), "to_school": taker.name, "to_foundation": org(taker),
            "status": row.status, "reject_reason": row.reject_reason, "from_at": row.from_at, "to_at": row.to_at,
            "can_decide": bool(waiting), "can_end": row.status in ("pending", "active") and ending(ctx, mine, giver),
            **stamps(db, ctx, row)}


def ending(ctx: Ctx, mine: set[str], giver: School) -> bool:
    return bool(mine) or (ctx.has("school_admin") and ctx.school_id == giver.id)


@router.get("")
def list_shares(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if not any(ctx.has(r) for r in ("foundation", "principal", "school_admin")):
        deny(db, request, ctx, "list_shares")
    schools = foundation_schools(db, ctx) | ({ctx.school_id} if ctx.has("principal") or ctx.has("school_admin") else set())
    rows = db.scalars(select(MaterialShare).join(Material, Material.id == MaterialShare.material_id)
                      .where(or_(Material.school_id.in_(schools), MaterialShare.to_school_id.in_(schools)))
                      .order_by(MaterialShare.created_at.desc()))
    return [share_json(db, ctx, r) for r in rows]


@router.post("", status_code=201, dependencies=SAVE)
def create_share(data: NewShare, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Diajukan Admin Sekolah pemilik materi, dengan mengetik kode sekolah tujuan."""
    material = db.get(Material, data.material_id)
    if not material or not ctx.has("school_admin") or material.owner != "school" or material.school_id != ctx.school_id:
        deny(db, request, ctx, "create_share", target=data.material_id)
    if not material.live_id or material.status != "active":
        fail(409, "not_published")
    target = db.scalar(select(School).where(School.code == data.to_code.strip().upper()))
    if not target or not usable_school(db, target.id):
        fail(422, "school_not_found")
    if target.id == ctx.school_id:
        fail(422, "same_school")
    row = MaterialShare(material_id=material.id, to_school_id=target.id)
    db.add(row)
    flush_or(db, "share_exists")
    audit(db, request, "create_share", actor=ctx.user.id, target=material.id, school=ctx.school_id,
          detail={"after": {"to_school": target.name}})
    db.commit()
    return share_json(db, ctx, row)


def one_share(db: Session, request: Request, ctx: Ctx, share_id: uuid.UUID, action: str):
    row = db.get(MaterialShare, share_id, with_for_update=True)
    mine = sides(db, ctx, row) if row else set()
    giver = db.get(School, db.get(Material, row.material_id).school_id) if row else None
    if not row or not (mine or (action == "end_share" and ending(ctx, mine, giver))):
        deny(db, request, ctx, action, target=share_id)
    return row, mine, giver


@router.post("/{share_id}/approve", dependencies=SAVE)
def approve(share_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Dua sekolah di yayasan yang sama cukup satu persetujuan, karena yayasannya mewakili keduanya."""
    row, mine, giver = one_share(db, request, ctx, share_id, "approve_share")
    waiting = {s for s in mine if getattr(row, f"{s}_at") is None}
    if row.status != "pending" or not waiting:
        fail(409, "already_decided")
    for side in waiting:
        setattr(row, f"{side}_at", now())
        setattr(row, f"{side}_by", ctx.user.id)
    if row.from_at and row.to_at:
        row.status = "active"
    audit(db, request, "approve_share", actor=ctx.user.id, target=row.material_id, school=giver.id,
          detail={"after": {"side": ", ".join(sorted(waiting)), "status": row.status}})
    db.commit()
    return share_json(db, ctx, row)


@router.post("/{share_id}/reject", dependencies=SAVE)
def reject(share_id: uuid.UUID, data: ReasonInput, request: Request, ctx: Ctx = Depends(context),
           db: Session = Depends(get_db)):
    row, _, giver = one_share(db, request, ctx, share_id, "reject_share")
    if row.status != "pending":
        fail(409, "already_decided")
    change(db, request, ctx, row, {"status": "rejected", "reject_reason": data.reason.strip()}, "reject_share", school=giver.id)
    db.commit()
    return share_json(db, ctx, row)


@router.post("/{share_id}/end", dependencies=SAVE)
def end(share_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row, _, giver = one_share(db, request, ctx, share_id, "end_share")
    if row.status not in ("pending", "active"):
        fail(409, "already_decided")
    change(db, request, ctx, row, {"status": "ended"}, "end_share", school=giver.id)
    db.commit()
    return share_json(db, ctx, row)
