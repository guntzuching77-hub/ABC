"""AUTH-05 OTP siswa, AUTH-06 reset selain siswa."""
import uuid
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .. import config, mailer, security
from ..db import get_db
from ..deps import audit, fail, require_csrf, revoke_sessions
from ..rbac import Ctx, assigned_students, context, deny, foundation_schools, scope
from ..models import ClassStudent, ResetCode, User, now
from ..schemas import CodeReset, ResetConfirm, ResetRequest
from ..users import admin_limits, clear_failures, find_by_identifier

router = APIRouter(tags=["reset"])


def only_role(user: User, *allowed: str) -> bool:
    """True bila user punya role dan SEMUA rolenya termasuk yang diizinkan."""
    return bool(user.roles) and all(r.role in allowed for r in user.roles)


def issue_code(db: Session, user: User, kind: str, raw: str, created_by: uuid.UUID | None) -> ResetCode:
    # Kode baru membatalkan kode sebelumnya.
    db.execute(update(ResetCode).where(ResetCode.user_id == user.id, ResetCode.used_at.is_(None))
               .values(used_at=now()))
    row = ResetCode(user_id=user.id, kind=kind, code_hash=security.mac("reset", raw), created_by=created_by,
                    expires_at=now() + timedelta(hours=config.CODE_HOURS))
    db.add(row)
    return row


def finish_reset(db: Session, request: Request, user: User, row: ResetCode):
    """Langkah penutup yang sama untuk semua cara reset."""
    row.used_at = now()
    user.must_change_password = False
    clear_failures(user)
    revoke_sessions(db, user.id)
    audit(db, request, "reset_password", actor=user.id, target=user.id)


def redeem_code(db: Session, request: Request, identifier: str, code: str, kind: str, password: str):
    user = find_by_identifier(db, identifier, lock=True)
    row = None
    if user and user.status == "active":
        row = db.scalar(select(ResetCode).where(
            ResetCode.user_id == user.id, ResetCode.kind == kind, ResetCode.used_at.is_(None),
            ResetCode.expires_at > now(), ResetCode.attempts < config.CODE_MAX_ATTEMPTS).with_for_update())
    if not row or not security.equal(row.code_hash, security.mac("reset", code)):
        if row:
            row.attempts += 1
        audit(db, request, "reset_password", "bad_code", target=user.id if user else None)
        db.commit()
        fail(400, "bad_code")
    user.password_hash = security.hash_password(password)
    finish_reset(db, request, user, row)
    db.commit()


@router.post("/students/{student_id}/reset-otp", dependencies=[Depends(require_csrf)])
def student_reset_otp(student_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context),
                      db: Session = Depends(get_db)):
    """Guru, hanya untuk siswa yang ditugaskan di sekolah yang sedang aktif."""
    assigned = scope(db, ctx, "reset_otp", "C") is not None and db.scalar(
        assigned_students(ctx.user.id, ctx.school_id).where(ClassStudent.user_id == student_id).limit(1))
    student = db.get(User, student_id, with_for_update=True) if assigned else None
    if not student or student.status != "active" or not only_role(student, "student"):
        deny(db, request, ctx, "create_student_otp", target=student_id)
    code = security.numeric_code()
    row = issue_code(db, student, "otp", code, ctx.user.id)
    audit(db, request, "create_student_otp", actor=ctx.user.id, target=student.id, school=ctx.school_id)
    db.commit()
    return {"code": code, "expires_at": row.expires_at, "student_name": student.name}


@router.post("/users/{user_id}/reset-code", dependencies=[Depends(require_csrf)])
def admin_reset_code(user_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context),
                     db: Session = Depends(get_db)):
    """School Admin untuk guru & orang tua di sekolahnya; Foundation untuk School Admin di yayasannya."""
    schools = scope(db, ctx, "users", "U")
    target = db.get(User, user_id, with_for_update=True) if schools is not None else None
    school = None
    if target and target.status == "active" and target.id != ctx.user.id:
        theirs = {r.school_id for r in target.roles}
        mine = {r.school_id for r in ctx.user.roles if r.role == "school_admin"}
        if (ctx.has("school_admin") and only_role(target, "teacher", "parent")
                and ctx.school_id in theirs and theirs <= mine
                and {r.role for r in target.roles} <= admin_limits(ctx)):
            school = ctx.school_id
        elif (ctx.has("foundation") and target.has_role("school_admin")
              and only_role(target, "school_admin", "teacher", "parent")
              and theirs <= foundation_schools(db, ctx)):
            school = next(r.school_id for r in target.roles if r.role == "school_admin")
    if not school:
        deny(db, request, ctx, "create_reset_code", target=user_id)
    code = security.numeric_code()
    row = issue_code(db, target, "admin", code, ctx.user.id)
    audit(db, request, "create_reset_code", actor=ctx.user.id, target=target.id, school=school)
    db.commit()
    return {"code": code, "expires_at": row.expires_at, "user_name": target.name}


@router.post("/auth/reset/otp", dependencies=[Depends(require_csrf)])
def reset_with_otp(data: CodeReset, request: Request, db: Session = Depends(get_db)):
    redeem_code(db, request, data.identifier, data.code, "otp", data.new_password)
    return {"ok": True}


@router.post("/auth/reset/request", dependencies=[Depends(require_csrf)])
def reset_request(data: ResetRequest, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Jawaban selalu sama, ada atau tidaknya akun."""
    user = find_by_identifier(db, data.email, lock=True)
    if user and user.email and user.status == "active" and user.roles and not user.has_role("student"):
        recent = db.scalar(select(ResetCode.id).where(
            ResetCode.user_id == user.id, ResetCode.kind == "link",
            ResetCode.created_at > now() - timedelta(minutes=1)))
        if not recent:
            token = security.new_token()
            issue_code(db, user, "link", token, None)
            audit(db, request, "reset_request", target=user.id)
            # Token di bagian #, sehingga tidak ikut terkirim ke log server.
            link = f"{config.FRONTEND_URL}/reset#token={token}"
            tasks.add_task(mailer.send, user.email, "Reset password E-TALE",
                           f"Buka link ini untuk membuat password baru (berlaku 1 jam, sekali pakai):\n{link}\n\n"
                           f"Open this link to set a new password (valid for 1 hour, single use).")
    db.commit()
    return {"ok": True}


@router.post("/auth/reset/confirm", dependencies=[Depends(require_csrf)])
def reset_confirm(data: ResetConfirm, request: Request, db: Session = Depends(get_db)):
    if data.token:
        row = db.scalar(select(ResetCode).where(
            ResetCode.code_hash == security.mac("reset", data.token), ResetCode.kind == "link"))
        user = db.get(User, row.user_id, with_for_update=True) if row else None
        if row:
            db.refresh(row, with_for_update=True)
        if not row or row.used_at or row.expires_at <= now() or not user or user.status != "active":
            audit(db, request, "reset_password", "bad_link", target=user.id if user else None)
            db.commit()
            fail(400, "bad_code")
        user.password_hash = security.hash_password(data.new_password)
        finish_reset(db, request, user, row)
        db.commit()
    elif data.identifier and data.code:
        redeem_code(db, request, data.identifier, data.code, "admin", data.new_password)
    else:
        fail(400, "bad_code")
    return {"ok": True}
