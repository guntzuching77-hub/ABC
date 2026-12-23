"""AUTH-07: Super Admin tanpa kode tidak mendapat sesi."""
import time

import pyotp

ADMIN = "superadmin@example.test"


def enroll(client):
    assert client.login(ADMIN).json() == {"mfa_required": True}
    assert client.get("/auth/mfa/status").json() == {"configured": False}
    return client.act("/auth/mfa/setup").json()


def test_no_session_without_code(client):
    client.login(ADMIN)
    assert client.cookies.get("etale_session") is None
    assert client.get("/auth/me").status_code == 401


def test_enroll_login_replay_and_recovery(client):
    data = enroll(client)
    assert data["qr"].startswith("data:image/svg+xml") and len(data["recovery_codes"]) == 8
    totp = pyotp.TOTP(data["secret"])
    code = totp.at(time.time())
    assert client.act("/auth/mfa/verify", {"code": code}).status_code == 200
    assert client.get("/auth/me").status_code == 200

    client.act("/auth/logout")
    client.login(ADMIN)
    assert client.act("/auth/mfa/setup").status_code == 409
    assert client.act("/auth/mfa/verify", {"code": code}).status_code == 401  # kode dipakai ulang
    recovery = data["recovery_codes"][0]
    assert client.act("/auth/mfa/verify", {"code": recovery}).status_code == 200
    client.act("/auth/logout")
    client.login(ADMIN)
    assert client.act("/auth/mfa/verify", {"code": recovery}).status_code == 401  # sekali pakai


def test_wrong_codes_lock_account(client):
    enroll(client)
    for _ in range(5):
        assert client.act("/auth/mfa/verify", {"code": "abcdefghij"}).status_code == 401
    assert client.act("/auth/mfa/verify", {"code": "abcdefghij"}).json()["detail"] == "mfa_expired"
    assert client.login(ADMIN).status_code == 401


def test_verify_without_password_step(client):
    assert client.act("/auth/mfa/verify", {"code": "123456"}).status_code == 401


def test_skip_mfa_only_when_enabled(client, monkeypatch):
    monkeypatch.setattr("app.config.MFA_SKIP", True)
    assert client.login(ADMIN).json()["mfa_required"] is False
    assert client.get("/auth/me").status_code == 200
