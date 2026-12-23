"""Data "dibuat/diubah oleh" untuk daftar. Super Admin tetap melihat nama samaran (SEC-03)."""
from sqlalchemy.orm import Session

from .models import Stamped, User
from .rbac import Ctx


def stamps(db: Session, ctx: Ctx, row: Stamped) -> dict:
    def who(user_id):
        user = db.get(User, user_id) if user_id else None
        if not user:
            return None
        hide = ctx.has("super_admin") and user.id != ctx.user.id
        return f"User-{str(user.id)[:8]}" if hide else user.name

    return {"created_at": row.created_at, "created_by": who(row.created_by),
            "updated_at": row.updated_at, "updated_by": who(row.updated_by)}
