"""ORG-01: master jenjang. Semua pengelola boleh membaca; hanya Super Admin yang mengubah."""
import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import EducationLevel, SchoolClass
from ..rbac import Ctx, context, deny, scope
from ..schemas import LevelData, LevelStatus, NewLevel
from ..stamps import stamps
from ..usage import used_levels

router = APIRouter(prefix="/levels", tags=["levels"])
SPECIAL = {"TERPADU", "LAINNYA"}  # pilihan jenjang sekolah yang bukan master


def level_json(db: Session, ctx: Ctx, row: EducationLevel, used: set):
    return {"id": str(row.id), "code": row.code, "name": row.name, "grade_from": row.grade_from,
            "grade_to": row.grade_to, "status": row.status, **stamps(db, ctx, row), "in_use": row.id in used}


def one_level(db: Session, request: Request, ctx: Ctx, level_id: uuid.UUID, letter: str, action: str) -> EducationLevel:
    row = db.get(EducationLevel, level_id, with_for_update=True) if scope(db, ctx, "platform", letter) else None
    if not row:
        deny(db, request, ctx, action, target=level_id)
    return row


@router.get("")
def list_levels(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if all(scope(db, ctx, feature, "R") is None for feature in ("platform", "schools", "assignment")):
        deny(db, request, ctx, "list_levels")
    rows = list(db.scalars(select(EducationLevel).order_by(EducationLevel.grade_from.nulls_first(), EducationLevel.code)))
    used = used_levels(db, [r.id for r in rows])
    return [level_json(db, ctx, r, used) for r in rows]


@router.post("", status_code=201, dependencies=[Depends(require_csrf)])
def create_level(data: NewLevel, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if scope(db, ctx, "platform", "C") is None:
        deny(db, request, ctx, "create_level")
    values = {**data.model_dump(), "code": data.code.upper(), "name": data.name.strip()}
    if values["code"] in SPECIAL:
        fail(409, "code_taken")
    row = EducationLevel(**values)
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        fail(409, "code_taken")
    audit(db, request, "create_level", actor=ctx.user.id, target=row.id, detail={"after": values})
    db.commit()
    return level_json(db, ctx, row, set())


@router.patch("/{level_id}", dependencies=[Depends(require_csrf)])
def update_level(level_id: uuid.UUID, data: LevelData, request: Request, ctx: Ctx = Depends(context),
                 db: Session = Depends(get_db)):
    row = one_level(db, request, ctx, level_id, "U", "update_level")
    before = {f: getattr(row, f) for f in ("name", "grade_from", "grade_to")}
    after = {**data.model_dump(), "name": data.name.strip()}
    for field, value in after.items():
        setattr(row, field, value)
    # Kelas yang sudah ada tidak boleh jatuh di luar rentang baru.
    if any(not row.fits(g) for g in db.scalars(select(SchoolClass.grade).where(SchoolClass.level_id == row.id))):
        db.rollback()
        fail(409, "level_has_classes")
    if before != after:
        audit(db, request, "update_level", actor=ctx.user.id, target=row.id, detail={"before": before, "after": after})
    db.commit()
    return level_json(db, ctx, row, used_levels(db, [row.id]))


@router.post("/{level_id}/status", dependencies=[Depends(require_csrf)])
def level_status(level_id: uuid.UUID, data: LevelStatus, request: Request, ctx: Ctx = Depends(context),
                 db: Session = Depends(get_db)):
    row = one_level(db, request, ctx, level_id, "U", "update_level")
    if row.status != data.status:
        audit(db, request, "update_level", actor=ctx.user.id, target=row.id,
              detail={"before": {"status": row.status}, "after": {"status": data.status}})
        row.status = data.status
    db.commit()
    return level_json(db, ctx, row, used_levels(db, [row.id]))


@router.delete("/{level_id}", status_code=204, dependencies=[Depends(require_csrf)])
def delete_level(level_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = one_level(db, request, ctx, level_id, "D", "delete_level")
    if used_levels(db, [row.id]):
        fail(409, "in_use")
    audit(db, request, "delete_level", actor=ctx.user.id, target=row.id,
          detail={"before": {"code": row.code, "name": row.name}})
    db.delete(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        fail(409, "in_use")
