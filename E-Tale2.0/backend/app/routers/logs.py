"""SEC-02: layar log sesuai cakupan. Hanya baca."""
import uuid
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import false, func, or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import fail
from ..models import AuditLog, School, User, UserRole
from ..rbac import ALL, Ctx, assigned_students, context, deny, scope
from .users import alias

router = APIRouter(tags=["logs"])
SIZES = (20, 50, 100)  # pilihan jumlah baris per halaman; bawaannya 20
PERSONAL = {"name", "email", "phone"}
WIB = timezone(timedelta(hours=7))


def visibility(db: Session, ctx: Ctx):
    """Syarat SQL untuk baris log yang boleh dilihat."""
    conditions = []
    wide = [r for r in ctx.roles if r.role in ("foundation", "principal", "school_admin")]
    if wide:
        schools = scope(db, ctx, "activity_log", "R")
        people = select(UserRole.user_id).where(UserRole.school_id.in_(schools))
        conditions.append(AuditLog.school_id.in_(schools))
        # Kejadian tanpa sekolah (mis. login) milik orang di sekolah tersebut.
        conditions.append(AuditLog.school_id.is_(None) & (AuditLog.actor_id.in_(people)
                                                          | AuditLog.target_id.in_(people)))
    if ctx.has("teacher"):
        mine = assigned_students(ctx.user.id, ctx.school_id)
        conditions.append(AuditLog.actor_id.in_(mine) | (AuditLog.target_id.in_(mine)
                                                         & (AuditLog.school_id == ctx.school_id)))
    if ctx.has("material_creator"):  # belum ada materi: hanya aktivitasnya sendiri
        conditions.append(AuditLog.actor_id == ctx.user.id)
    return or_(*conditions) if conditions else false()


@router.get("/logs")
def read_logs(request: Request, date_from: date | None = None, date_to: date | None = None,
              school_id: uuid.UUID | None = None, user: str = "", role: str = "", action: str = "", page: int = 1, size: int = 20,
              ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    schools = scope(db, ctx, "activity_log", "R")
    if schools is None:
        deny(db, request, ctx, "read_logs")
    if page < 1 or size not in SIZES:
        fail(422, "invalid_input")
    hidden = ctx.has("super_admin")
    conditions = [] if schools == ALL else [visibility(db, ctx)]
    if date_from:
        conditions.append(AuditLog.time >= datetime.combine(date_from, time.min, WIB))
    if date_to:
        conditions.append(AuditLog.time < datetime.combine(date_to, time.min, WIB) + timedelta(days=1))
    if school_id:
        conditions.append(AuditLog.school_id == school_id)
    if role:
        conditions.append(AuditLog.actor_role.contains(role, autoescape=True))
    if action:
        conditions.append(AuditLog.action == action)
    if user.strip() and not hidden:  # Super Admin tidak bisa mencari lewat nama
        conditions.append(AuditLog.actor_id.in_(select(User.id).where(User.name.icontains(user.strip(), autoescape=True))))
    total = db.scalar(select(func.count()).select_from(AuditLog).where(*conditions))
    rows = list(db.scalars(select(AuditLog).where(*conditions).order_by(AuditLog.time.desc(), AuditLog.id)
                           .limit(size).offset((page - 1) * size)))
    ids = {i for r in rows for i in (r.actor_id, r.target_id) if i}
    names = {u.id: u.name for u in db.scalars(select(User).where(User.id.in_(ids)))}
    school_names = {s.id: s.name for s in db.scalars(select(School).where(School.id.in_({r.school_id for r in rows})))}

    def who(i):
        if not i:
            return None
        if i not in names:
            return str(i)[:8]
        return alias(i) if hidden and i != ctx.user.id else names[i]

    def clean(detail):
        if not detail or not hidden:
            return detail
        return {k: {f: ("•••" if f in PERSONAL else v) for f, v in part.items()} for k, part in detail.items()}

    return {"total": total, "page": page, "size": size, "items": [
        {"id": str(r.id), "time": r.time, "actor": who(r.actor_id), "role": r.actor_role,
         "school": school_names.get(r.school_id), "action": r.action, "object": who(r.target_id), "result": r.result,
         "detail": clean(r.detail), "ip": None if hidden else r.ip} for r in rows]}
