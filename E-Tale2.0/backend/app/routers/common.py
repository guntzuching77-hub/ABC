"""Potongan kecil yang dipakai bersama oleh router Sprint 6-10."""
import uuid
from datetime import date

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..deps import audit, fail
from ..models import Foundation, School, User
from ..rbac import ALL, Ctx, deny, scope


def need(db: Session, request: Request, ctx: Ctx, feature: str, letter: str, action: str, target=None):
    """Cakupan sekolah untuk fitur ini, atau ditolak dan dicatat."""
    schools = scope(db, ctx, feature, letter)
    if schools is None:
        deny(db, request, ctx, action, target=target)
    return schools


def platform(db: Session, request: Request, ctx: Ctx, feature: str, letter: str, action: str, target=None):
    """Hanya Super Admin."""
    if need(db, request, ctx, feature, letter, action, target) != ALL:
        deny(db, request, ctx, action, target=target)


def flush_or(db: Session, code: str):
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        fail(409, code)


def one(db: Session, request: Request, ctx: Ctx, model, row_id, action: str, *, lock: bool = True):
    row = db.get(model, row_id, with_for_update=lock or None)
    if not row:
        deny(db, request, ctx, action, target=row_id)
    return row


def plain(values: dict) -> dict:
    """Agar bisa disimpan di log (JSON)."""
    return {k: str(v) if isinstance(v, (uuid.UUID, date)) else v for k, v in values.items()}


def change(db: Session, request: Request, ctx: Ctx, row, values: dict, action: str, *, school=None):
    """Isi kolom dan catat nilai sebelum dan sesudahnya."""
    changed = {k: v for k, v in values.items() if getattr(row, k) != v}
    if changed:
        before = {k: getattr(row, k) for k in changed}
        for key, value in changed.items():
            setattr(row, key, value)
        audit(db, request, action, actor=ctx.user.id, target=getattr(row, "id", None) if not isinstance(
            getattr(row, "id", None), int) else None, school=school, detail={"before": plain(before), "after": plain(changed)})
    return changed


def org_names(db: Session, model, ids) -> dict[uuid.UUID, str]:
    wanted = {i for i in ids if i}
    return dict(db.execute(select(model.id, model.name).where(model.id.in_(wanted))).all()) if wanted else {}


def school_names(db: Session, ids):
    return org_names(db, School, ids)


def foundation_names(db: Session, ids):
    return org_names(db, Foundation, ids)


def user_names(db: Session, ctx: Ctx, ids) -> dict[uuid.UUID, str]:
    """Nama orang; Super Admin melihat samaran (SEC-03)."""
    if ctx.has("super_admin"):
        return {i: f"User-{str(i)[:8]}" for i in ids if i}
    return org_names(db, User, ids)


def page_ok(page: int, size: int):
    if page < 1 or size not in (20, 50, 100):
        fail(422, "invalid_input")
