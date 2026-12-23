from datetime import timedelta

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from . import config, security
from .db import get_db
from .models import AuditLog, LoginSession, User, UserRole, now

SESSION_COOKIE = "etale_session"
CSRF_COOKIE = "etale_csrf"
MFA_COOKIE = "etale_mfa"


def fail(status: int, code: str):
    raise HTTPException(status, detail=code)


def audit(db: Session, request: Request, action: str, result: str = "ok", *, actor=None, target=None, school=None,
          detail: dict | None = None):
    roles = sorted(set(db.scalars(select(UserRole.role).where(UserRole.user_id == actor)))) if actor else []
    db.add(AuditLog(action=action, result=result, actor_id=actor, target_id=target, school_id=school,
                    actor_role=",".join(roles) or None, detail=detail,
                    ip=request.client.host if request.client else None))


def set_cookie(response: Response, name: str, value: str, *, httponly: bool = True, max_age: int | None = None):
    response.set_cookie(name, value, httponly=httponly, secure=config.COOKIE_SECURE,
                        samesite="lax", path="/", max_age=max_age)


def clear_cookie(response: Response, name: str):
    response.delete_cookie(name, path="/", secure=config.COOKIE_SECURE, samesite="lax")


# --- CSRF: token acak, ditandatangani, dan terikat pada sesi ---
def issue_csrf(response: Response, session_token: str = "") -> str:
    nonce = security.new_token()
    token = f"{nonce}.{security.mac('csrf', nonce + ':' + session_token)}"
    set_cookie(response, CSRF_COOKIE, token, httponly=False)
    return token


def valid_csrf(token: str, session_token: str) -> bool:
    nonce, _, signature = token.partition(".")
    return bool(signature) and security.equal(signature, security.mac("csrf", nonce + ":" + session_token))


def require_csrf(request: Request):
    header = request.headers.get("x-csrf-token", "")
    cookie = request.cookies.get(CSRF_COOKIE, "")
    session_token = request.cookies.get(SESSION_COOKIE, "")
    if not header or not security.equal(header, cookie):
        fail(403, "csrf")
    if not valid_csrf(cookie, session_token):
        fail(403, "csrf")


# --- Sesi ---
def create_session(db: Session, response: Response, user: User) -> str:
    token = security.new_token()
    db.add(LoginSession(user_id=user.id, token_hash=security.sha256(token),
                        expires_at=now() + timedelta(hours=config.SESSION_MAX_HOURS)))
    set_cookie(response, SESSION_COOKIE, token)
    clear_cookie(response, MFA_COOKIE)
    return issue_csrf(response, token)


def revoke_sessions(db: Session, user_id, except_id=None):
    query = update(LoginSession).where(LoginSession.user_id == user_id, LoginSession.revoked_at.is_(None))
    if except_id:
        query = query.where(LoginSession.id != except_id)
    db.execute(query.values(revoked_at=now()))


def current_session(request: Request, db: Session = Depends(get_db)) -> tuple[LoginSession, User]:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        fail(401, "not_logged_in")
    session = db.scalar(select(LoginSession).where(LoginSession.token_hash == security.sha256(token)))
    moment = now()
    if (not session or session.revoked_at or moment >= session.expires_at
            or moment - session.last_seen_at >= timedelta(minutes=config.SESSION_IDLE_MINUTES)):
        fail(401, "not_logged_in")
    user = db.get(User, session.user_id)
    if not user or user.status != "active":
        fail(401, "not_logged_in")
    session.last_seen_at = moment
    db.commit()
    db.info["actor"] = user.id  # dipakai untuk "dibuat oleh" dan "diubah oleh"
    return session, user


def current_user(pair=Depends(current_session)) -> User:
    return pair[1]
