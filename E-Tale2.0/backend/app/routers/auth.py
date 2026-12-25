"""AUTH-02 login, AUTH-03 sesi & logout, AUTH-04 batas percobaan, ganti password."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import clock, config, security
from ..billing import arrears
from ..db import get_db
from ..deps import (CSRF_COOKIE, MFA_COOKIE, SESSION_COOKIE, audit, clear_cookie, create_session, current_session,
                    fail, issue_csrf, require_csrf, revoke_sessions, set_cookie, valid_csrf)
from ..models import AuditLog, School, User, now
from ..rbac import Ctx, context, context_any, deny, permissions
from ..schemas import ChangePassword, Login, SwitchSchool
from ..users import clear_failures, find_by_identifier, is_locked, register_failure

router = APIRouter(prefix="/auth", tags=["auth"])


def pending_token(user: User) -> str:
    """Bukti 'password sudah benar' untuk langkah kedua. Bukan sesi."""
    expires = int(datetime.now(timezone.utc).timestamp()) + config.MFA_PENDING_MINUTES * 60
    body = f"{user.id}.{expires}"
    return f"{body}.{security.mac('mfa-pending', body + user.password_hash)}"


def suspended(db: Session, user: User) -> bool:
    if not user.roles or any(r.role in ("super_admin", "material_creator") for r in user.roles):
        return False
    schools = {r.school_id for r in user.roles if r.school_id}
    foundations = {r.foundation_id for r in user.roles if r.foundation_id}
    late = {**(found := arrears(db, schools, foundations))[0], **found[1]}
    return all(late.get(i, ("ok",))[0] == "blocked" for i in schools | foundations)


@router.get("/csrf")
def csrf(request: Request, response: Response):
    session_token = request.cookies.get(SESSION_COOKIE, "")
    existing = request.cookies.get(CSRF_COOKIE, "")
    if existing and valid_csrf(existing, session_token):
        return {"csrf_token": existing}
    return {"csrf_token": issue_csrf(response, session_token)}


def too_many(db: Session, request: Request) -> bool:
    """HRD-05: tebakan password ke banyak akun dari satu alamat IP."""
    return bool(request.client) and db.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.time > now() - timedelta(minutes=config.LOCK_MINUTES), AuditLog.action == "login", AuditLog.ip == request.client.host,
        AuditLog.result.in_(("unknown_account", "bad_password")))) >= config.IP_MAX_FAILED


@router.post("/login", dependencies=[Depends(require_csrf)])
def login(data: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    if too_many(db, request):
        fail(429, "too_many_attempts")
    user = find_by_identifier(db, data.identifier, lock=True)
    password_ok = security.verify_password(user.password_hash if user else security.DUMMY_HASH, data.password)

    reason = None
    if not user:
        reason = "unknown_account"
    elif is_locked(user):
        reason = "locked"
    elif user.status != "active":
        reason = "inactive"
    elif not password_ok:
        reason = "bad_password"
        if register_failure(user):
            audit(db, request, "account_locked", target=user.id)

    if reason:
        audit(db, request, "login", reason, target=user.id if user else None)
        db.commit()
        fail(401, "bad_credentials")  # pesan selalu sama

    if user.has_role("super_admin") and not config.MFA_SKIP:
        # Hitungan gagal baru dihapus setelah kode kedua benar.
        set_cookie(response, MFA_COOKIE, pending_token(user), max_age=config.MFA_PENDING_MINUTES * 60)
        audit(db, request, "login_password_ok", actor=user.id)
        db.commit()
        return {"mfa_required": True}

    if suspended(db, user):  # password benar, tetapi semua sekolah atau yayasannya menunggak 14 hari
        audit(db, request, "login", "suspended", actor=user.id)
        db.commit()
        fail(403, "suspended")

    clear_failures(user)
    token = create_session(db, response, user)
    skipped = config.MFA_SKIP and user.has_role("super_admin")
    audit(db, request, "login", "mfa_skipped" if skipped else "ok", actor=user.id)
    db.commit()
    return {"mfa_required": False, "csrf_token": token}


@router.post("/logout", dependencies=[Depends(require_csrf)])
def logout(request: Request, response: Response, pair=Depends(current_session), db: Session = Depends(get_db)):
    session, user = pair
    db.merge(session).revoked_at = datetime.now(timezone.utc)
    audit(db, request, "logout", actor=user.id)
    db.commit()
    clear_cookie(response, SESSION_COOKIE)
    clear_cookie(response, CSRF_COOKIE)
    return {"ok": True}


@router.get("/me")
def me(ctx: Ctx = Depends(context_any), db: Session = Depends(get_db)):
    user = ctx.user
    roles = []
    for r in ctx.roles:  # hanya role yang berlaku di sekolah aktif
        school = db.get(School, r.school_id) if r.school_id else None
        roles.append({"role": r.role, "school": school.name if school else None})
    schools = [{"id": str(s.id), "name": s.name} for s in ctx.schools]
    return {"id": str(user.id), "name": user.name, "roles": roles, "schools": schools,
            "active_school_id": str(ctx.school_id) if ctx.school_id else None,
            "billing": {"level": ctx.billing, "days_late": max(((clock.today() - i.due_on).days for i in ctx.overdue), default=0)},
            "permissions": permissions(db, ctx), "must_change_password": user.must_change_password}


@router.post("/switch-school", dependencies=[Depends(require_csrf)])
def switch_school(data: SwitchSchool, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if data.school_id not in {s.id for s in ctx.schools}:
        deny(db, request, ctx, "switch_school", target=data.school_id)
    db.merge(ctx.session).active_school_id = data.school_id
    audit(db, request, "switch_school", actor=ctx.user.id, school=data.school_id)
    db.commit()
    return {"ok": True}


@router.post("/password", dependencies=[Depends(require_csrf)])
def change_password(data: ChangePassword, request: Request, pair=Depends(current_session),
                    db: Session = Depends(get_db)):
    session = pair[0]
    user = db.get(User, pair[1].id, with_for_update=True, populate_existing=True)
    if is_locked(user) or not security.verify_password(user.password_hash, data.current_password):
        if not is_locked(user) and register_failure(user):
            audit(db, request, "account_locked", target=user.id)
            revoke_sessions(db, user.id)
        audit(db, request, "change_password", "failed", actor=user.id)
        db.commit()
        fail(400, "wrong_current_password")
    if data.new_password == data.current_password:
        fail(400, "same_password")
    user.password_hash = security.hash_password(data.new_password)
    user.must_change_password = False
    clear_failures(user)
    revoke_sessions(db, user.id, except_id=session.id)
    audit(db, request, "change_password", actor=user.id)
    db.commit()
    return {"ok": True}
