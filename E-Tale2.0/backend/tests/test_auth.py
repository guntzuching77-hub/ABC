"""AUTH-01 s/d AUTH-04 dan ganti password: kasus berhasil dan ditolak."""
from datetime import timedelta

import pytest
from sqlalchemy import select, text, update

from app.db import SessionLocal, engine
from app.models import AuditLog, LoginSession, User, now

from .conftest import PASSWORD

GURU = "guru@example.test"


def actions():
    with SessionLocal() as db:
        return [(a.action, a.result) for a in db.scalars(select(AuditLog))]


def test_health(client):
    assert client.get("/health").json() == {"ok": True}


@pytest.mark.parametrize("identifier", [GURU, "GURU@Example.test", "081200000001", "+62 812-0000-0001"])
def test_login_email_or_phone(client, identifier):
    assert client.login(identifier).status_code == 200
    me = client.get("/auth/me").json()
    assert me["name"] == "Guru Contoh" and me["roles"][0]["role"] == "teacher"


def test_wrong_password_and_unknown_account_look_the_same(client):
    a = client.login(GURU, "salah-sekali")
    b = client.login("tidakada@example.test", "salah-sekali")
    assert (a.status_code, a.json()) == (b.status_code, b.json()) == (401, {"detail": "bad_credentials"})


def test_inactive_user_cannot_login(client, users):
    with SessionLocal() as db:
        db.execute(update(User).where(User.id == users["guru"].id).values(status="inactive"))
        db.commit()
    assert client.login(GURU).status_code == 401


def test_csrf_required(client):
    body = {"identifier": GURU, "password": PASSWORD}
    assert client.post("/auth/login", json=body).status_code == 403
    client.get("/auth/csrf")
    assert client.post("/auth/login", json=body, headers={"x-csrf-token": "palsu"}).status_code == 403
    client.login(GURU)
    assert client.post("/auth/logout").status_code == 403
    assert client.get("/auth/me").status_code == 200


def test_cookie_flags(client):
    header = client.login(GURU).headers.get_list("set-cookie")
    session = next(h for h in header if h.startswith("etale_session="))
    assert "HttpOnly" in session and "SameSite=lax" in session


def test_old_cookie_rejected_after_logout(client):
    client.login(GURU)
    old = client.cookies.get("etale_session")
    assert client.act("/auth/logout").status_code == 200
    client.cookies.set("etale_session", old)
    assert client.get("/auth/me").status_code == 401


@pytest.mark.parametrize("values", [
    lambda: {"last_seen_at": now() - timedelta(minutes=31)},
    lambda: {"expires_at": now() - timedelta(seconds=1)},
])
def test_session_expires(client, values):
    client.login(GURU)
    with SessionLocal() as db:
        db.execute(update(LoginSession).values(**values()))
        db.commit()
    assert client.get("/auth/me").status_code == 401


def test_sixth_attempt_rejected_and_recorded(client):
    for _ in range(5):
        assert client.login(GURU, "salah-sekali").status_code == 401
    r = client.login(GURU)  # password benar, tetapi terkunci
    assert (r.status_code, r.json()) == (401, {"detail": "bad_credentials"})
    assert ("login", "locked") in actions() and ("account_locked", "ok") in actions()
    with SessionLocal() as db:
        db.execute(update(User).values(locked_until=now() - timedelta(seconds=1)))
        db.commit()
    assert client.login(GURU).status_code == 200


def test_change_password_ends_other_sessions(client, other):
    client.login(GURU)
    other.login(GURU)
    bad = client.act("/auth/password", {"current_password": "salah", "new_password": "password-baru-1"})
    assert bad.status_code == 400
    ok = client.act("/auth/password", {"current_password": PASSWORD, "new_password": "password-baru-1"})
    assert ok.status_code == 200
    assert client.get("/auth/me").status_code == 200
    assert other.get("/auth/me").status_code == 401
    assert other.login(GURU, "password-baru-1").status_code == 200


def test_invalid_input_does_not_echo_password(client):
    client.login(GURU)
    r = client.act("/auth/password", {"current_password": PASSWORD, "new_password": "pendek"})
    assert r.status_code == 422 and "pendek" not in r.text and PASSWORD not in r.text


def test_audit_log_is_append_only_and_clean(client):
    client.login(GURU)
    for sql in ("DELETE FROM audit_logs", "UPDATE audit_logs SET result='x'", "TRUNCATE audit_logs"):
        with pytest.raises(Exception, match="hanya bisa ditambah"), engine.begin() as c:
            c.execute(text(sql))
    with engine.connect() as c:
        dump = str(c.execute(text("SELECT * FROM audit_logs")).all())
        stored = c.scalar(text("SELECT password_hash FROM users WHERE email=:e"), {"e": GURU})
    assert PASSWORD not in dump and stored.startswith("$argon2id$")
