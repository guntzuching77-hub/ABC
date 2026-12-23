"""AUTH-07 verifikasi 2 langkah Super Admin (TOTP + kode cadangan)."""
import secrets
import uuid
from datetime import datetime, timezone

import pyotp
import segno
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from .. import security
from ..db import get_db
from ..deps import MFA_COOKIE, audit, create_session, fail, require_csrf
from ..models import MfaSecret, User
from ..schemas import MfaCode
from ..users import clear_failures, is_locked, register_failure

router = APIRouter(prefix="/auth/mfa", tags=["mfa"])


def pending_user(request: Request, db: Session = Depends(get_db)) -> User:
    parts = request.cookies.get(MFA_COOKIE, "").split(".")
    if len(parts) == 3 and parts[1].isdigit():
        user_id, expires, signature = parts
        if int(expires) > datetime.now(timezone.utc).timestamp():
            try:
                user = db.get(User, uuid.UUID(user_id), with_for_update=True)
            except ValueError:
                user = None
            if (user and user.status == "active" and user.has_role("super_admin") and not is_locked(user)
                    and security.equal(signature,
                                       security.mac("mfa-pending", f"{user_id}.{expires}{user.password_hash}"))):
                return user
    fail(401, "mfa_expired")


@router.get("/status")
def status(user: User = Depends(pending_user), db: Session = Depends(get_db)):
    row = db.get(MfaSecret, user.id)
    return {"configured": bool(row and row.confirmed_at)}


@router.post("/setup", dependencies=[Depends(require_csrf)])
def setup(request: Request, user: User = Depends(pending_user), db: Session = Depends(get_db)):
    row = db.get(MfaSecret, user.id)
    if row and row.confirmed_at:
        fail(409, "mfa_already_set")
    secret = pyotp.random_base32()
    recovery = [secrets.token_hex(5) for _ in range(8)]
    if not row:
        row = MfaSecret(user_id=user.id)
        db.add(row)
    row.secret_encrypted = security.encrypt(secret)
    row.recovery_code_hashes = ",".join(security.mac("recovery", c) for c in recovery)
    audit(db, request, "mfa_setup", actor=user.id)
    db.commit()
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email or user.phone, issuer_name="E-TALE")
    return {"secret": secret, "qr": segno.make(uri).svg_data_uri(scale=4, border=2), "recovery_codes": recovery}


def check_code(row: MfaSecret, code: str) -> bool:
    code = code.replace(" ", "").replace("-", "").lower()
    if len(code) == 6 and code.isdigit():
        totp = pyotp.TOTP(security.decrypt(row.secret_encrypted))
        step = int(datetime.now(timezone.utc).timestamp()) // totp.interval
        for candidate in (step - 1, step, step + 1):
            if candidate > row.last_used_step and security.equal(totp.generate_otp(candidate), code):
                row.last_used_step = candidate
                return True
        return False
    hashes = [h for h in row.recovery_code_hashes.split(",") if h]
    digest = security.mac("recovery", code)
    if row.confirmed_at and digest in hashes:
        hashes.remove(digest)  # sekali pakai
        row.recovery_code_hashes = ",".join(hashes)
        return True
    return False


@router.post("/verify", dependencies=[Depends(require_csrf)])
def verify(data: MfaCode, request: Request, response: Response, user: User = Depends(pending_user),
           db: Session = Depends(get_db)):
    row = db.get(MfaSecret, user.id)
    if not row or not check_code(row, data.code):
        if register_failure(user):
            audit(db, request, "account_locked", target=user.id)
        audit(db, request, "mfa_verify", "failed", target=user.id)
        db.commit()
        fail(401, "bad_mfa_code")
    row.confirmed_at = row.confirmed_at or datetime.now(timezone.utc)
    clear_failures(user)
    token = create_session(db, response, user)
    audit(db, request, "login", actor=user.id)
    db.commit()
    return {"csrf_token": token}
