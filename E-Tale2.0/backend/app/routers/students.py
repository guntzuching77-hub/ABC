"""RBAC-04: guru hanya melihat siswa yang ditugaskan, di sekolah yang sedang aktif."""
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..rbac import Ctx, assigned_students, context, deny, scope

router = APIRouter(tags=["students"])


@router.get("/students")
def my_students(request: Request, q: str = "", ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if scope(db, ctx, "reset_otp", "C") is None:  # hanya guru
        deny(db, request, ctx, "list_students")
    query = (select(User).where(User.id.in_(assigned_students(ctx.user.id, ctx.school_id)), User.status == "active")
             .order_by(User.name).limit(100))
    if q.strip():
        query = query.where(User.name.icontains(q.strip(), autoescape=True))
    return [{"id": str(u.id), "name": u.name} for u in db.scalars(query)]
