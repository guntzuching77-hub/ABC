"""ORG-06: pindah yayasan dengan persetujuan dua pihak, seperti transfer domain.

Pihak asal  = yayasan sekarang, atau Admin Sekolah (akses penuh) bila sekolah berdiri sendiri.
Pihak tujuan = yayasan yang akan menerima.
Super Admin boleh mengajukan dan membatalkan, tetapi tidak bisa menyetujui atas nama siapa pun.
"""
import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import Foundation, FoundationTransfer, School, now
from ..rbac import Ctx, context, deny, foundation_ids, transfer_school, usable_foundation, usable_school
from ..schemas import NewFoundationTransfer, RejectInput

router = APIRouter(prefix="/transfers", tags=["transfers"])


def sides(ctx: Ctx, db: Session, row: FoundationTransfer) -> set[str]:
    """Pihak yang diwakili pengguna ini pada permintaan ini."""
    mine = foundation_ids(ctx)
    found = set()
    if row.from_foundation_id in mine or (
            row.from_foundation_id is None and transfer_school(db, ctx) == row.school_id):
        found.add("from")
    if row.to_foundation_id in mine:
        found.add("to")
    return found


def requester_side(row: FoundationTransfer) -> str | None:
    """Pihak yang mengajukan. Pengajuan Super Admin tidak punya pihak pengaju."""
    return "from" if row.requested_as == "from" else None


def transfer_json(db: Session, ctx: Ctx, row: FoundationTransfer):
    school = db.get(School, row.school_id)
    source = db.get(Foundation, row.from_foundation_id) if row.from_foundation_id else None
    own = sides(ctx, db, row)
    requester = requester_side(row)
    waiting = {s for s in ("from", "to") if not getattr(row, f"{s}_at")} if row.status == "pending" else set()
    # Nama orang dari pihak lain tidak ditampilkan, cukup nama organisasinya.
    return {"id": str(row.id), "code": school.code, "name": school.name, "status": row.status, "note": row.note, "reject_reason": row.reject_reason,
            "from_name": source.name if source else None, "to_name": db.get(Foundation, row.to_foundation_id).name,
            "requested_as": row.requested_as, "from_at": row.from_at, "to_at": row.to_at, "closed_at": row.closed_at,
            "created_at": row.created_at, "updated_at": row.updated_at,
            "can_approve": bool(own & waiting), "can_reject": bool(own - {requester}) and row.status == "pending",
            "can_cancel": row.status == "pending" and (ctx.has("super_admin") or "from" in own)}


def one(db: Session, request: Request, ctx: Ctx, transfer_id: uuid.UUID, action: str) -> FoundationTransfer:
    row = db.get(FoundationTransfer, transfer_id, with_for_update=True)
    if not row or not (ctx.has("super_admin") or sides(ctx, db, row)):
        deny(db, request, ctx, action, target=transfer_id)
    return row


def inactive(db: Session, *foundations: uuid.UUID | None, school: School):
    """Sebutkan mana yang nonaktif, supaya pengguna tahu apa yang harus diaktifkan."""
    if school.status != "active":
        name, code = school.name, "inactive_school"
    else:
        off = next(f for f in foundations if f and not usable_foundation(db, f))
        name, code = db.get(Foundation, off).name, "inactive_foundation"
    db.rollback()
    fail(422, f"{code}:{name}")


def names(db: Session, row: FoundationTransfer) -> dict:
    source = db.get(Foundation, row.from_foundation_id) if row.from_foundation_id else None
    return {"from": source.code if source else None, "to": db.get(Foundation, row.to_foundation_id).code}


@router.get("")
def list_transfers(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    mine, own_school = foundation_ids(ctx), transfer_school(db, ctx)
    query = select(FoundationTransfer).order_by(FoundationTransfer.created_at.desc())
    if not ctx.has("super_admin"):
        if not mine and not own_school:
            deny(db, request, ctx, "list_transfers")
        query = query.where(or_(FoundationTransfer.from_foundation_id.in_(mine),
                                FoundationTransfer.to_foundation_id.in_(mine),
                                FoundationTransfer.from_foundation_id.is_(None)
                                & (FoundationTransfer.school_id == own_school)))
    return [transfer_json(db, ctx, r) for r in db.scalars(query)]


@router.post("", status_code=201, dependencies=[Depends(require_csrf)])
def request_transfer(data: NewFoundationTransfer, request: Request, ctx: Ctx = Depends(context),
                     db: Session = Depends(get_db)):
    school = db.get(School, data.school_id, with_for_update=True)
    party = bool(school) and (school.foundation_id in foundation_ids(ctx) if school.foundation_id
                              else transfer_school(db, ctx) == school.id)
    if not school or not (party or ctx.has("super_admin")):
        deny(db, request, ctx, "request_transfer", target=data.school_id)
    target = db.scalar(select(Foundation).where(Foundation.code == data.to_code.strip().upper()))
    if not target or target.status != "active":
        fail(422, "foundation_not_found")
    if target.id == school.foundation_id:
        fail(422, "same_foundation")
    if not usable_school(db, school.id):
        inactive(db, school.foundation_id, school=school)
    row = FoundationTransfer(school_id=school.id, from_foundation_id=school.foundation_id, to_foundation_id=target.id,
                             requested_as="from" if party else "platform", note=(data.note or "").strip() or None)
    if party:  # yang mengajukan sekaligus menyetujui untuk pihaknya
        row.from_at, row.from_by = now(), ctx.user.id
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        fail(409, "transfer_pending")
    audit(db, request, "request_transfer", actor=ctx.user.id, target=school.id, school=school.id,
          detail={"after": names(db, row)})
    db.commit()
    return transfer_json(db, ctx, row)


@router.post("/{transfer_id}/approve", dependencies=[Depends(require_csrf)])
def approve(transfer_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = one(db, request, ctx, transfer_id, "approve_transfer")
    own = sides(ctx, db, row)
    if not own:
        deny(db, request, ctx, "approve_transfer", target=transfer_id)  # Super Admin tidak mewakili pihak mana pun
    if row.status != "pending":
        fail(409, "transfer_closed")
    for side in own:
        if not getattr(row, f"{side}_at"):
            setattr(row, f"{side}_at", now())
            setattr(row, f"{side}_by", ctx.user.id)
    audit(db, request, "approve_transfer", actor=ctx.user.id, target=row.school_id, school=row.school_id,
          detail={"after": {"side": "+".join(sorted(own))}})
    if row.from_at and row.to_at:
        school = db.get(School, row.school_id, with_for_update=True, populate_existing=True)
        if school.foundation_id != row.from_foundation_id:
            db.rollback()
            fail(409, "transfer_closed")
        if not usable_school(db, school.id) or not usable_foundation(db, row.to_foundation_id):
            inactive(db, school.foundation_id, row.to_foundation_id, school=school)
        # Hak akses yayasan dihitung dari kolom ini, jadi langsung ikut berpindah bersama datanya.
        school.foundation_id = row.to_foundation_id
        row.status, row.closed_at = "approved", now()
        audit(db, request, "move_foundation", actor=ctx.user.id, target=school.id, school=school.id,
              detail={"before": {"foundation": names(db, row)["from"]}, "after": {"foundation": names(db, row)["to"]}})
    db.commit()
    return transfer_json(db, ctx, row)


def close(db: Session, request: Request, ctx: Ctx, row: FoundationTransfer, status: str, action: str):
    if row.status != "pending":
        fail(409, "transfer_closed")
    row.status, row.closed_at = status, now()
    audit(db, request, action, actor=ctx.user.id, target=row.school_id, school=row.school_id,
          detail={"after": names(db, row)})
    db.commit()
    return transfer_json(db, ctx, row)


@router.post("/{transfer_id}/reject", dependencies=[Depends(require_csrf)])
def reject(transfer_id: uuid.UUID, data: RejectInput, request: Request, ctx: Ctx = Depends(context),
           db: Session = Depends(get_db)):
    """Pihak yang diminta menyetujui boleh menolak, dengan alasan. Pengaju memakai batalkan."""
    row = one(db, request, ctx, transfer_id, "reject_transfer")
    if not sides(ctx, db, row) - {requester_side(row)} - {None}:
        deny(db, request, ctx, "reject_transfer", target=transfer_id)
    row.reject_reason = data.reason
    return close(db, request, ctx, row, "rejected", "reject_transfer")


@router.post("/{transfer_id}/cancel", dependencies=[Depends(require_csrf)])
def cancel(transfer_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = one(db, request, ctx, transfer_id, "cancel_transfer")
    if not (ctx.has("super_admin") or "from" in sides(ctx, db, row)):
        deny(db, request, ctx, "cancel_transfer", target=transfer_id)
    return close(db, request, ctx, row, "cancelled", "cancel_transfer")
