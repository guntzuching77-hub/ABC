"""USR-05: kelas, jenjang (grade), dan penugasan guru. Riwayat tidak dihapus."""
import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import ClassStudent, ClassTeacher, SchoolClass, User, UserRole, now, touch
from ..rbac import Ctx, context, deny, scope
from ..schemas import ClassUpdate, Member, NewClass
from ..stamps import stamps
from ..usage import used_classes

router = APIRouter(prefix="/classes", tags=["classes"])
TABLES = {"student": ClassStudent, "teacher": ClassTeacher}


def allowed(db: Session, request: Request, ctx: Ctx, letter: str, action: str):
    """Selalu di sekolah aktif."""
    schools = scope(db, ctx, "assignment", letter)
    if schools is None or ctx.school_id not in schools:
        deny(db, request, ctx, action)


def one_class(db: Session, request: Request, ctx: Ctx, class_id: uuid.UUID, action: str) -> SchoolClass:
    row = db.get(SchoolClass, class_id)
    if not row or row.school_id != ctx.school_id:
        deny(db, request, ctx, action, target=class_id)
    return row


def class_json(db: Session, ctx: Ctx, c: SchoolClass):
    def members(table):
        query = (select(User.id, User.name).join(table, table.user_id == User.id)
                 .where(table.class_id == c.id, table.ended_at.is_(None), User.status == "active").order_by(User.name))
        return [{"id": str(i), "name": n} for i, n in db.execute(query)]

    return {"id": str(c.id), "code": c.code, "name": c.name, "grade": c.grade, **stamps(db, ctx, c), "in_use": bool(used_classes(db, [c.id])),
            "students": members(ClassStudent), "teachers": members(ClassTeacher)}


@router.get("")
def list_classes(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    allowed(db, request, ctx, "R", "list_classes")
    query = select(SchoolClass).where(SchoolClass.school_id == ctx.school_id).order_by(SchoolClass.grade, SchoolClass.name)
    if not (ctx.has("school_admin") or ctx.has("principal")):  # guru: hanya kelasnya
        query = query.where(SchoolClass.id.in_(select(ClassTeacher.class_id).where(
            ClassTeacher.user_id == ctx.user.id, ClassTeacher.ended_at.is_(None))))
    return [class_json(db, ctx, c) for c in db.scalars(query)]


@router.post("", status_code=201, dependencies=[Depends(require_csrf)])
def create_class(data: NewClass, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    allowed(db, request, ctx, "C", "create_class")
    name = data.name.strip()
    if db.scalar(select(SchoolClass.id).where(SchoolClass.school_id == ctx.school_id, SchoolClass.name == name)):
        fail(409, "name_taken")
    row = SchoolClass(school_id=ctx.school_id, name=name, grade=data.grade)
    db.add(row)
    db.flush()
    audit(db, request, "create_class", actor=ctx.user.id, target=row.id, school=ctx.school_id,
          detail={"after": {"name": name, "grade": data.grade}})
    db.commit()
    return class_json(db, ctx, row)


@router.patch("/{class_id}", dependencies=[Depends(require_csrf)])
def update_class(class_id: uuid.UUID, data: ClassUpdate, request: Request, ctx: Ctx = Depends(context),
                 db: Session = Depends(get_db)):
    allowed(db, request, ctx, "U", "update_class")
    row = one_class(db, request, ctx, class_id, "update_class")
    name = data.name.strip()
    if db.scalar(select(SchoolClass.id).where(SchoolClass.school_id == ctx.school_id, SchoolClass.name == name,
                                              SchoolClass.id != row.id)):
        fail(409, "name_taken")
    before = {"name": row.name, "grade": row.grade}
    row.name, row.grade = name, data.grade
    if before != {"name": name, "grade": data.grade}:
        audit(db, request, "update_class", actor=ctx.user.id, target=row.id, school=ctx.school_id,
              detail={"before": before, "after": {"name": name, "grade": data.grade}})
    db.commit()
    return class_json(db, ctx, row)


@router.delete("/{class_id}", status_code=204, dependencies=[Depends(require_csrf)])
def delete_class(class_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    allowed(db, request, ctx, "C", "delete_class")
    row = one_class(db, request, ctx, class_id, "delete_class")
    if used_classes(db, [row.id]):
        fail(409, "in_use")
    audit(db, request, "delete_class", actor=ctx.user.id, target=row.id, school=ctx.school_id,
          detail={"before": {"name": row.name, "grade": row.grade}})
    db.delete(row)
    db.commit()


@router.post("/{class_id}/members", dependencies=[Depends(require_csrf)])
def add_member(class_id: uuid.UUID, data: Member, request: Request, ctx: Ctx = Depends(context),
               db: Session = Depends(get_db)):
    allowed(db, request, ctx, "U", "assign")
    row = one_class(db, request, ctx, class_id, "assign")
    user = db.get(User, data.user_id, with_for_update=True)
    if (not user or user.status != "active"
            or not any(r.role == data.kind and r.school_id == ctx.school_id for r in user.roles)):
        deny(db, request, ctx, "assign", target=data.user_id)
    table = TABLES[data.kind]
    current = list(db.scalars(select(table).where(table.user_id == user.id, table.ended_at.is_(None))))
    if not any(m.class_id == row.id for m in current):
        if data.kind == "student":  # siswa hanya di satu kelas; pindah kelas menutup yang lama
            for old in current:
                old.ended_at = now()
        db.add(table(class_id=row.id, user_id=user.id))
        touch(row, ctx.user.id)
        audit(db, request, "assign", actor=ctx.user.id, target=user.id, school=ctx.school_id,
              detail={"after": {"class_id": str(row.id), "as": data.kind}})
    db.commit()
    return class_json(db, ctx, row)


@router.post("/{class_id}/members/end", dependencies=[Depends(require_csrf)])
def end_member(class_id: uuid.UUID, data: Member, request: Request, ctx: Ctx = Depends(context),
               db: Session = Depends(get_db)):
    allowed(db, request, ctx, "U", "unassign")
    row = one_class(db, request, ctx, class_id, "unassign")
    table = TABLES[data.kind]
    for member in db.scalars(select(table).where(table.class_id == row.id, table.user_id == data.user_id,
                                                 table.ended_at.is_(None))):
        member.ended_at = now()
        touch(row, ctx.user.id)
        audit(db, request, "unassign", actor=ctx.user.id, target=data.user_id, school=ctx.school_id,
              detail={"before": {"class_id": str(row.id), "as": data.kind}})
    db.commit()
    return class_json(db, ctx, row)
