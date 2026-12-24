"""ORG-04: pengaturan per sekolah. Nilai yang memengaruhi tagihan hanya diubah Super Admin."""
import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, require_csrf
from ..models import SchoolSettings
from ..rbac import Ctx, context, deny
from ..schemas import SettingsUpdate
from .organizations import one_school

router = APIRouter(tags=["settings"])
DEFAULTS = {"teacher_materials": False, "assessment_repeats": 1, "selling": "package", "shared_teacher": "each",
            "fee_cycle": "monthly", "fee_skills": ""}


def settings_of(db: Session, school_id: uuid.UUID) -> dict:
    """Dipakai juga oleh fitur materi, assessment, dan tagihan di sprint berikutnya."""
    row = db.get(SchoolSettings, school_id)
    return {f: getattr(row, f) for f in SchoolSettings.FIELDS} if row else dict(DEFAULTS)


@router.get("/schools/{school_id}/settings")
def get_settings(school_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    one_school(db, request, ctx, school_id, "R", "read_settings")
    return settings_of(db, school_id)


@router.patch("/schools/{school_id}/settings", dependencies=[Depends(require_csrf)])
def update_settings(school_id: uuid.UUID, data: SettingsUpdate, request: Request, ctx: Ctx = Depends(context),
                    db: Session = Depends(get_db)):
    school = one_school(db, request, ctx, school_id, "U", "update_settings")
    db.refresh(school, with_for_update=True)  # dua perubahan bersamaan diantrikan
    before = settings_of(db, school_id)
    after = {**before, **data.model_dump(exclude_unset=True, exclude_none=True)}
    changed = {f for f in after if after[f] != before[f]}
    if changed & set(SchoolSettings.BILLING) and not ctx.has("super_admin"):
        deny(db, request, ctx, "update_settings", target=school_id)
    if changed:
        row = db.get(SchoolSettings, school_id)
        if not row:
            row = SchoolSettings(school_id=school_id)
            db.add(row)
        for field in after:
            setattr(row, field, after[field])
        audit(db, request, "update_settings", actor=ctx.user.id, target=school_id, school=school_id,
              detail={"before": {f: before[f] for f in changed}, "after": {f: after[f] for f in changed}})
    db.commit()
    return after
