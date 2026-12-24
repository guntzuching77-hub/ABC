"""ORG-07: profil siswa dan sertifikat TOEFL (opsional). Super Admin tidak bisa membukanya (SYS-12)."""
import uuid

from fastapi import APIRouter, Depends, Request, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import ClassStudent, EducationLevel, School, SchoolClass, StudentProfile, User, touch
from ..rbac import Ctx, assigned_students, context, deny
from ..schemas import StudentProfileData
from .organizations import image_type
from .users import manageable, masked, own_child, visible

router = APIRouter(tags=["profiles"])
MAX_CERTIFICATE_BYTES = 2 * 1024 * 1024


def readable(db: Session, request: Request, ctx: Ctx, student_id: uuid.UUID) -> User:
    """Siswa itu sendiri, orang tuanya, guru yang ditugaskan, atau pengelola di cakupannya."""
    user = db.get(User, student_id)
    if user and user.has_role("student") and not masked(ctx, user):
        if user.id == ctx.user.id or own_child(db, ctx, student_id):
            return user
        if ctx.has("teacher") and student_id in set(db.scalars(assigned_students(ctx.user.id, ctx.school_id))):
            return user
        if any(ctx.has(r) for r in ("foundation", "principal", "school_admin")):
            return visible(db, request, ctx, student_id, "read_profile")
    deny(db, request, ctx, "read_profile", target=student_id)


def writable(db: Session, request: Request, ctx: Ctx, student_id: uuid.UUID) -> User:
    user = manageable(db, request, ctx, student_id, "update_profile")
    if not user.has_role("student") or masked(ctx, user):
        deny(db, request, ctx, "update_profile", target=student_id)
    return user


def profile_json(db: Session, user: User):
    row = db.get(StudentProfile, user.id)
    history = db.execute(
        select(ClassStudent.started_at, ClassStudent.ended_at, SchoolClass.name, SchoolClass.grade, EducationLevel.code,
               School.name)
        .join(SchoolClass, SchoolClass.id == ClassStudent.class_id).join(School, School.id == SchoolClass.school_id)
        .join(EducationLevel, EducationLevel.id == SchoolClass.level_id)
        .where(ClassStudent.user_id == user.id).order_by(ClassStudent.started_at.desc()))
    return {"id": str(user.id), "code": user.code, "name": user.name, "email": user.email, "phone": user.phone,
            **{f: getattr(row, f) if row else None for f in StudentProfile.FIELDS},
            "has_certificate": bool(row and row.certificate_type),
            "classes": [{"from": a, "to": b, "name": name, "grade": grade, "level": level, "school": school}
                        for a, b, name, grade, level, school in history]}


def profile_row(db: Session, user: User) -> StudentProfile:
    row = db.get(StudentProfile, user.id)
    if not row:
        row = StudentProfile(user_id=user.id)
        db.add(row)
    return row


@router.get("/profile")
def my_profile(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if not ctx.has("student"):
        deny(db, request, ctx, "read_profile")
    return profile_json(db, ctx.user)


@router.get("/users/{student_id}/profile")
def get_profile(student_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    return profile_json(db, readable(db, request, ctx, student_id))


@router.patch("/users/{student_id}/profile", dependencies=[Depends(require_csrf)])
def update_profile(student_id: uuid.UUID, data: StudentProfileData, request: Request, ctx: Ctx = Depends(context),
                   db: Session = Depends(get_db)):
    user = writable(db, request, ctx, student_id)
    row, changed = profile_row(db, user), []
    for field, value in data.model_dump(exclude_unset=True).items():
        if getattr(row, field) != value:
            setattr(row, field, value)
            changed.append(field)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        fail(409, "nisn_taken")
    if changed:  # log mencatat isian mana yang berubah, bukan data pribadinya
        touch(user, ctx.user.id)
        audit(db, request, "update_profile", actor=ctx.user.id, target=user.id, school=ctx.school_id,
              detail={"after": {"fields": ", ".join(changed)}})
    db.commit()
    return profile_json(db, user)


@router.get("/users/{student_id}/certificate")
def get_certificate(student_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context),
                    db: Session = Depends(get_db)):
    user = readable(db, request, ctx, student_id)
    row = db.get(StudentProfile, user.id)
    if not row or not row.certificate_type:
        fail(404, "no_certificate")
    ending = row.certificate_type.rsplit("/", 1)[1]
    return Response(row.certificate, media_type=row.certificate_type,
                    headers={"Content-Disposition": f'attachment; filename="sertifikat-{user.code}.{ending}"'})


def set_certificate(db: Session, request: Request, ctx: Ctx, user: User, content: bytes | None, kind: str | None):
    row = profile_row(db, user)
    row.certificate, row.certificate_type = content, kind
    db.flush()
    touch(row, ctx.user.id)
    audit(db, request, "update_certificate", actor=ctx.user.id, target=user.id, school=ctx.school_id,
          detail={"after": {"certificate": kind or "-"}})
    db.commit()
    return profile_json(db, user)


@router.post("/users/{student_id}/certificate", dependencies=[Depends(require_csrf)])
def upload_certificate(student_id: uuid.UUID, file: UploadFile, request: Request, ctx: Ctx = Depends(context),
                       db: Session = Depends(get_db)):
    user = writable(db, request, ctx, student_id)
    content = file.file.read(MAX_CERTIFICATE_BYTES + 1)
    if len(content) > MAX_CERTIFICATE_BYTES:
        fail(422, "certificate_too_big")
    kind = "application/pdf" if content.startswith(b"%PDF-") else image_type(content)
    if not kind:
        fail(422, "bad_certificate")
    return set_certificate(db, request, ctx, user, content, kind)


@router.delete("/users/{student_id}/certificate", dependencies=[Depends(require_csrf)])
def delete_certificate(student_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context),
                       db: Session = Depends(get_db)):
    return set_certificate(db, request, ctx, writable(db, request, ctx, student_id), None, None)
