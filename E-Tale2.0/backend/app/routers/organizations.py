"""RBAC-05: kelola yayasan dan sekolah. Tidak ada hapus, hanya nonaktif."""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import EducationLevel, Foundation, FoundationTransfer, LoginSession, School, touch
from ..rbac import ALL, Ctx, context, deny, foundation_ids, scope, usable_foundation, usable_school
from ..schemas import FoundationUpdate, NewFoundation, NewSchool, OrgUpdate, SchoolUpdate
from ..stamps import stamps
from ..usage import used_foundations, used_schools

router = APIRouter(tags=["organizations"])

MAX_LOGO_BYTES = 500 * 1024


def org_json(db: Session, ctx: Ctx, row: Foundation | School):
    return {"id": str(row.id), "code": row.code, "name": row.name, "status": row.status, **stamps(db, ctx, row),
            **{field: getattr(row, field) for field in row.PROFILE}}


def foundation_json(db: Session, ctx: Ctx, f: Foundation):
    return {**org_json(db, ctx, f), "has_photo": f.photo_type is not None,
            "has_logo": f.logo_type is not None}


def foundation_rows(db: Session, ctx: Ctx, rows: list):
    used = used_foundations(db, [f.id for f in rows])
    counts = dict(db.execute(select(School.foundation_id, func.count())
                             .where(School.foundation_id.in_([f.id for f in rows]))
                             .group_by(School.foundation_id)).all())
    return [{**foundation_json(db, ctx, f), "in_use": f.id in used, "school_count": counts.get(f.id, 0)} for f in rows]


def school_json(db: Session, ctx: Ctx, s: School):
    return {**org_json(db, ctx, s), "foundation_id": str(s.foundation_id) if s.foundation_id else None, "subdomain": s.subdomain, "has_logo": s.logo_type is not None}


def save(db: Session, row):
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        fail(409, "code_taken")


def apply_update(db: Session, request: Request, ctx: Ctx, row, data: OrgUpdate, action: str, school=None):
    if data.status and not ctx.has("super_admin"):
        deny(db, request, ctx, action, target=row.id)  # hanya Super Admin yang mengaktifkan/menonaktifkan
    if data.name:
        row.name = data.name.strip()
    if data.status:
        row.status = data.status
    audit(db, request, action, actor=ctx.user.id, target=row.id, school=school)
    db.commit()


def check_level(db: Session, value: str | None):
    """Jenjang sekolah: kode dari master yang aktif, atau Terpadu/Lainnya."""
    if value and value not in ("Terpadu", "Lainnya") and not db.scalar(
            select(EducationLevel.id).where(EducationLevel.code == value, EducationLevel.status == "active")):
        fail(422, "bad_level")


@router.get("/foundations")
def list_foundations(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if scope(db, ctx, "foundations", "R") is None:
        deny(db, request, ctx, "list_foundations")
    query = select(Foundation).order_by(Foundation.name)
    if not ctx.has("super_admin"):
        query = query.where(Foundation.id.in_(foundation_ids(ctx)))
    return foundation_rows(db, ctx, list(db.scalars(query)))


@router.post("/foundations", status_code=201, dependencies=[Depends(require_csrf)])
def create_foundation(data: NewFoundation, request: Request, ctx: Ctx = Depends(context),
                      db: Session = Depends(get_db)):
    if scope(db, ctx, "foundations", "C") is None:
        deny(db, request, ctx, "create_foundation")
    row = Foundation(name=data.name.strip(), code=data.code.upper(),
                     **data.model_dump(include=set(Foundation.PROFILE)))
    save(db, row)
    audit(db, request, "create_foundation", actor=ctx.user.id, target=row.id)
    db.commit()
    return foundation_json(db, ctx, row)


def one_foundation(db: Session, request: Request, ctx: Ctx, foundation_id: uuid.UUID, letter: str,
                   action: str) -> Foundation:
    allowed = scope(db, ctx, "foundations", letter) is not None and (
        ctx.has("super_admin") or foundation_id in foundation_ids(ctx))
    row = db.get(Foundation, foundation_id) if allowed else None
    if not row:
        deny(db, request, ctx, action, target=foundation_id)
    return row


def set_profile(row: Foundation | School, data: BaseModel):
    """Hanya isian yang dikirim; yang tidak dikirim tetap."""
    for field, value in data.model_dump(exclude_unset=True, include=set(row.PROFILE)).items():
        setattr(row, field, value)


@router.patch("/foundations/{foundation_id}", dependencies=[Depends(require_csrf)])
def update_foundation(foundation_id: uuid.UUID, data: FoundationUpdate, request: Request,
                      ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = one_foundation(db, request, ctx, foundation_id, "U", "update_foundation")
    set_profile(row, data)
    apply_update(db, request, ctx, row, data, "update_foundation")
    return foundation_json(db, ctx, row)


@router.delete("/foundations/{foundation_id}", status_code=204, dependencies=[Depends(require_csrf)])
def delete_foundation(foundation_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context),
                      db: Session = Depends(get_db)):
    """Hanya yayasan yang belum dipakai. Yang sudah dipakai cukup dinonaktifkan."""
    if scope(db, ctx, "foundations", "D") is None or not ctx.has("super_admin"):
        deny(db, request, ctx, "delete_foundation", target=foundation_id)
    row = db.get(Foundation, foundation_id, with_for_update=True)
    if not row:
        deny(db, request, ctx, "delete_foundation", target=foundation_id)
    if used_foundations(db, [row.id]):
        fail(409, "in_use")
    audit(db, request, "delete_foundation", actor=ctx.user.id, target=row.id,
          detail={"before": {"code": row.code, "name": row.name}})
    db.delete(row)
    try:
        db.commit()
    except IntegrityError:  # dipakai tepat saat akan dihapus
        db.rollback()
        fail(409, "in_use")


@router.get("/schools")
def list_schools(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    schools = scope(db, ctx, "schools", "R")
    if schools is None:
        deny(db, request, ctx, "list_schools")
    query = select(School).order_by(School.name)
    if schools != ALL:
        query = query.where(School.id.in_(schools))
    rows = list(db.scalars(query))
    used = used_schools(db, [s.id for s in rows])
    return [{**school_json(db, ctx, s), "in_use": s.id in used} for s in rows]


def one_school(db: Session, request: Request, ctx: Ctx, school_id: uuid.UUID, letter: str, action: str) -> School:
    schools = scope(db, ctx, "schools", letter)
    row = db.get(School, school_id) if schools is not None and (schools == ALL or school_id in schools) else None
    if not row:
        deny(db, request, ctx, action, target=school_id)
    return row


@router.get("/schools/{school_id}")
def get_school(school_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    return school_json(db, ctx, one_school(db, request, ctx, school_id, "R", "read_school"))


@router.post("/schools", status_code=201, dependencies=[Depends(require_csrf)])
def create_school(data: NewSchool, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if scope(db, ctx, "schools", "C") is None:  # ORG-04: hanya Super Admin
        deny(db, request, ctx, "create_school")
    if data.foundation_id and not usable_foundation(db, data.foundation_id):
        fail(422, "inactive_org")
    check_level(db, data.level)
    row = School(name=data.name.strip(), code=data.code.upper(), foundation_id=data.foundation_id,
                 **data.model_dump(include=set(School.PROFILE)))
    save(db, row)
    audit(db, request, "create_school", actor=ctx.user.id, target=row.id, school=row.id)
    db.commit()
    return school_json(db, ctx, row)


def assign_foundation(db: Session, request: Request, ctx: Ctx, row: School, target: uuid.UUID | None):
    """Super Admin menetapkan yayasan langsung, hanya bila sekolah belum punya yayasan atau yayasannya nonaktif.
    Selain itu tetap lewat pindah yayasan dengan persetujuan dua pihak (ORG-06)."""
    if not ctx.has("super_admin"):
        deny(db, request, ctx, "assign_foundation", target=row.id)
    if not usable_foundation(db, target):
        fail(422, "inactive_org")
    db.refresh(row, with_for_update=True)  # bergiliran dengan pengajuan dan persetujuan pindah
    if usable_foundation(db, row.foundation_id):
        fail(409, "needs_transfer")
    if db.scalar(select(FoundationTransfer.id).where(FoundationTransfer.school_id == row.id,
                                                     FoundationTransfer.status == "pending")):
        fail(409, "transfer_pending")
    before = db.get(Foundation, row.foundation_id).code if row.foundation_id else None
    row.foundation_id = target
    audit(db, request, "assign_foundation", actor=ctx.user.id, target=row.id, school=row.id,
          detail={"before": {"foundation": before}, "after": {"foundation": db.get(Foundation, target).code}})


@router.patch("/schools/{school_id}", dependencies=[Depends(require_csrf)])
def update_school(school_id: uuid.UUID, data: SchoolUpdate, request: Request, ctx: Ctx = Depends(context),
                  db: Session = Depends(get_db)):
    row = one_school(db, request, ctx, school_id, "U", "update_school")
    sent = data.model_fields_set
    if "foundation_id" in sent and data.foundation_id != row.foundation_id:
        assign_foundation(db, request, ctx, row, data.foundation_id)
    if data.level != row.level and "level" in sent:
        check_level(db, data.level)
    if "subdomain" in sent and data.subdomain != row.subdomain:
        if not ctx.has("super_admin"):
            deny(db, request, ctx, "update_school", target=row.id)
        if data.subdomain and db.scalar(select(School.id).where(School.subdomain == data.subdomain)):
            fail(409, "subdomain_taken")
        row.subdomain = data.subdomain
    set_profile(row, data)
    apply_update(db, request, ctx, row, data, "update_school", school=row.id)
    return school_json(db, ctx, row)


def image_type(content: bytes) -> str | None:
    """Ditentukan dari isi file, bukan nama. SVG ditolak karena bisa berisi skrip."""
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def read_image(file: UploadFile) -> tuple[bytes, str]:
    content = file.file.read(MAX_LOGO_BYTES + 1)
    if len(content) > MAX_LOGO_BYTES:
        fail(422, "logo_too_big")
    kind = image_type(content)
    if not kind:
        fail(422, "bad_image")
    return content, kind


FoundationImage = Literal["photo", "logo"]  # foto pengurus, logo yayasan


@router.get("/foundations/{foundation_id}/{image}")
def get_foundation_image(foundation_id: uuid.UUID, image: FoundationImage, request: Request,
                         ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = one_foundation(db, request, ctx, foundation_id, "R", "read_foundation")
    kind = getattr(row, f"{image}_type")
    if not kind:
        fail(404, f"no_{image}")
    return Response(getattr(row, image), media_type=kind, headers={"X-Content-Type-Options": "nosniff"})


def set_foundation_image(db: Session, request: Request, ctx: Ctx, row: Foundation, image: str,
                         content: bytes | None, kind: str | None):
    setattr(row, image, content)
    setattr(row, f"{image}_type", kind)
    touch(row, ctx.user.id)
    audit(db, request, f"update_foundation_{image}", actor=ctx.user.id, target=row.id)
    db.commit()
    return foundation_json(db, ctx, row)


@router.post("/foundations/{foundation_id}/{image}", dependencies=[Depends(require_csrf)])
def upload_foundation_image(foundation_id: uuid.UUID, image: FoundationImage, file: UploadFile, request: Request,
                            ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = one_foundation(db, request, ctx, foundation_id, "U", "update_foundation")
    return set_foundation_image(db, request, ctx, row, image, *read_image(file))


@router.delete("/foundations/{foundation_id}/{image}", dependencies=[Depends(require_csrf)])
def delete_foundation_image(foundation_id: uuid.UUID, image: FoundationImage, request: Request,
                            ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = one_foundation(db, request, ctx, foundation_id, "U", "update_foundation")
    return set_foundation_image(db, request, ctx, row, image, None, None)


@router.get("/schools/{school_id}/logo")
def get_logo(school_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = one_school(db, request, ctx, school_id, "R", "read_school")
    if not row.logo_type:
        fail(404, "no_logo")
    return Response(row.logo, media_type=row.logo_type, headers={"X-Content-Type-Options": "nosniff"})


def set_logo(db: Session, request: Request, ctx: Ctx, row: School, content: bytes | None, kind: str | None):
    row.logo, row.logo_type = content, kind
    touch(row, ctx.user.id)
    audit(db, request, "update_school_logo", actor=ctx.user.id, target=row.id, school=row.id)
    db.commit()
    return school_json(db, ctx, row)


@router.post("/schools/{school_id}/logo", dependencies=[Depends(require_csrf)])
def upload_logo(school_id: uuid.UUID, file: UploadFile, request: Request, ctx: Ctx = Depends(context),
                db: Session = Depends(get_db)):
    row = one_school(db, request, ctx, school_id, "U", "update_school")
    if not usable_school(db, row.id):
        fail(422, "inactive_org")
    return set_logo(db, request, ctx, row, *read_image(file))


@router.delete("/schools/{school_id}/logo", dependencies=[Depends(require_csrf)])
def delete_logo(school_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = one_school(db, request, ctx, school_id, "U", "update_school")
    return set_logo(db, request, ctx, row, None, None)


@router.delete("/schools/{school_id}", status_code=204, dependencies=[Depends(require_csrf)])
def delete_school(school_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = one_school(db, request, ctx, school_id, "C", "delete_school")  # yang boleh membuat: Super Admin
    if used_schools(db, [row.id]):
        fail(409, "in_use")
    audit(db, request, "delete_school", actor=ctx.user.id, target=row.id, school=row.id,
          detail={"before": {"code": row.code, "name": row.name}})
    db.execute(update(LoginSession).where(LoginSession.active_school_id == row.id).values(active_school_id=None))
    db.delete(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        fail(409, "in_use")
