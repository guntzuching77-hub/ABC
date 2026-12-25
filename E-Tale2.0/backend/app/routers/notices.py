"""NTF-02, NTF-03: kotak pemberitahuan dan pilihan saluran."""
import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .. import config
from ..db import get_db
from ..deps import audit, require_csrf
from ..models import now
from ..models_learning import Notification, NotificationPreference
from ..notify import FICTIONAL, whatsapp_allowed
from ..rbac import Ctx, context, deny
from ..schemas_learning import Preferences

router = APIRouter(prefix="/notifications", tags=["notifications"])
SAVE = [Depends(require_csrf)]


@router.get("")
def list_notifications(ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.user_id == ctx.user.id).order_by(Notification.created_at.desc()).limit(50))
    unread = db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == ctx.user.id, Notification.read_at.is_(None)))
    return {"unread": unread, "items": [{"id": str(r.id), "kind": r.kind, "data": r.data, "link": r.link, "at": r.created_at,
                                         "read": r.read_at is not None} for r in rows]}


@router.post("/read", dependencies=SAVE)
def read_all(ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == ctx.user.id, Notification.read_at.is_(None)).values(read_at=now()))
    db.commit()
    return {"unread": 0}


@router.post("/{notification_id}/read", dependencies=SAVE)
def read_one(notification_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = db.get(Notification, notification_id)
    if not row or row.user_id != ctx.user.id:
        deny(db, request, ctx, "read_notification", target=notification_id)
    row.read_at = row.read_at or now()
    db.commit()
    return {"ok": True}


def preferences_json(db: Session, ctx: Ctx) -> dict:
    row, user = db.get(NotificationPreference, ctx.user.id), ctx.user
    return {"email": row.email if row else True, "whatsapp": row.whatsapp if row else False, "language": row.language if row else "id",
            "has_email": bool(user.email) and not user.email.endswith(FICTIONAL), "has_phone": bool(user.phone),
            "whatsapp_ready": config.WHATSAPP_READY, "whatsapp_allowed": whatsapp_allowed(db, user)}


@router.get("/preferences")
def read_preferences(ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    return preferences_json(db, ctx)


@router.put("/preferences", dependencies=SAVE)
def save_preferences(data: Preferences, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Menyalakan WhatsApp adalah persetujuan penerima; waktunya disimpan."""
    row = db.get(NotificationPreference, ctx.user.id)
    if not row:
        row = NotificationPreference(user_id=ctx.user.id, email=True, whatsapp=False, language="id")
        db.add(row)
    values = data.model_dump(exclude_none=True)
    changed = {k: v for k, v in values.items() if getattr(row, k) != v}
    if "whatsapp" in changed:
        row.whatsapp_at = now()
    for key, value in changed.items():
        setattr(row, key, value)
    if set(changed) - {"language"}:
        audit(db, request, "change_notifications", actor=ctx.user.id, target=ctx.user.id, school=ctx.school_id, detail={"after": changed})
    db.commit()
    return preferences_json(db, ctx)
