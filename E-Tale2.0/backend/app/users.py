from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, security
from .models import User, now


def find_by_identifier(db: Session, identifier: str, *, lock: bool = False) -> User | None:
    kind, value = security.normalize_identifier(identifier)
    if not value:
        return None
    query = select(User).where(getattr(User, kind) == value)
    if lock:  # percobaan paralel diantrikan supaya hitungan gagal tidak bisa diakali
        query = query.with_for_update()
    return db.scalar(query)


def is_locked(user: User) -> bool:
    return bool(user.locked_until and user.locked_until > now())


def register_failure(user: User) -> bool:
    """Tambah hitungan gagal; True bila percobaan ini membuat akun terkunci."""
    if user.locked_until and user.locked_until <= now():
        user.failed_count, user.locked_until = 0, None
    user.failed_count += 1
    if user.failed_count >= config.MAX_FAILED:
        user.locked_until = now() + timedelta(minutes=config.LOCK_MINUTES)
        return True
    return False


def clear_failures(user: User) -> None:
    user.failed_count, user.locked_until = 0, None


# --- Sprint 3: siapa boleh memberi role apa ---
ADMIN_ROLES = {"school_admin", "teacher", "student", "parent"}
GRANT = {
    "super_admin": {"foundation", "school_admin", "principal", "teacher", "student", "parent", "material_creator"},
    "foundation": {"school_admin", "principal", "teacher", "student", "parent"},
    "principal": {"teacher", "student", "parent"},
}


def admin_limits(ctx) -> set[str]:
    """Role yang boleh dikelola School Admin ini di sekolah aktif (USR-02)."""
    allowed: set[str] = set()
    for r in ctx.roles:
        if r.role == "school_admin":
            allowed |= set(r.limits.split(",")) if r.limits else ADMIN_ROLES
    return allowed


def grantable(ctx, letter: str) -> set[str]:
    """letter 'C' = membuat/memberi role, 'U' = mengubah/menonaktifkan."""
    allowed: set[str] = set()
    for r in ctx.roles:
        if r.role == "school_admin":
            allowed |= admin_limits(ctx)
        elif r.role in GRANT and not (r.role == "principal" and letter == "C"):
            allowed |= GRANT[r.role]
    return allowed
