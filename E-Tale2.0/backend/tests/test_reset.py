"""AUTH-05 OTP siswa dan AUTH-06 reset selain siswa."""
import re
from datetime import timedelta
from pathlib import Path

from sqlalchemy import update

from app.db import SessionLocal
from app.models import ResetCode, User, now

SISWA = "siswa.a@example.test"
BARU = "password-baru-1"
OUTBOX = Path("/tmp/etale-test-outbox.log")


def make_otp(teacher, users, key="siswaA"):
    return teacher.act(f"/students/{users[key].id}/reset-otp")


def use_otp(client, code, identifier=SISWA):
    return client.act("/auth/reset/otp", {"identifier": identifier, "code": code, "new_password": BARU})


def wrong(code):
    return f"{(int(code) + 1) % 1_000_000:06d}"


def test_otp_flow_single_use_and_ends_sessions(client, other, users):
    other.login(SISWA)
    client.login("guru@example.test")
    assert [s["name"] for s in client.get("/students").json()] == [f"Siswa Contoh {x}" for x in "ABC"]
    code = make_otp(client, users).json()["code"]
    assert re.fullmatch(r"\d{6}", code)
    assert use_otp(other, code).status_code == 200
    assert other.get("/auth/me").status_code == 401
    assert use_otp(other, code).status_code == 400  # sudah terpakai
    assert other.login(SISWA, BARU).status_code == 200


def test_other_teacher_and_non_teacher_denied(client, users):
    client.login("guru2@example.test")
    assert client.get("/students").json() == []
    assert make_otp(client, users).status_code == 403
    client.login("admin@example.test")
    assert make_otp(client, users).status_code == 403


def test_teacher_cannot_otp_an_adult(client, users):
    client.login("guru@example.test")
    assert make_otp(client, users, "guru2").status_code == 403


def test_expired_and_replaced_codes_rejected(client, other, users):
    client.login("guru@example.test")
    first = make_otp(client, users).json()["code"]
    second = make_otp(client, users).json()["code"]
    if first != second:
        assert use_otp(other, first).status_code == 400
    with SessionLocal() as db:
        db.execute(update(ResetCode).values(expires_at=now() - timedelta(seconds=1)))
        db.commit()
    assert use_otp(other, second).status_code == 400


def test_code_dies_after_five_wrong_tries(client, other, users):
    client.login("guru@example.test")
    code = make_otp(client, users).json()["code"]
    for _ in range(5):
        assert use_otp(other, wrong(code)).status_code == 400
    assert use_otp(other, code).status_code == 400


def test_inactive_cannot_reset(client, other, users):
    client.login("guru@example.test")
    code = make_otp(client, users).json()["code"]
    with SessionLocal() as db:
        db.execute(update(User).where(User.id == users["siswaA"].id).values(status="inactive"))
        db.commit()
    assert use_otp(other, code).status_code == 400


def test_email_link_single_use(client):
    OUTBOX.unlink(missing_ok=True)
    unknown = client.act("/auth/reset/request", {"email": "tidakada@example.test"})
    student = client.act("/auth/reset/request", {"email": SISWA})
    assert not OUTBOX.exists()
    real = client.act("/auth/reset/request", {"email": "guru@example.test"})
    assert unknown.json() == student.json() == real.json() == {"ok": True}
    token = re.search(r"#token=([\w-]+)", OUTBOX.read_text()).group(1)
    body = {"token": token, "new_password": BARU}
    assert client.act("/auth/reset/confirm", body).status_code == 200
    assert client.act("/auth/reset/confirm", body).status_code == 400
    assert client.login("guru@example.test", BARU).status_code == 200


def test_admin_code_for_phone_only_parent(client, other, users):
    client.login("admin@example.test")
    code = client.act(f"/users/{users['ortu'].id}/reset-code").json()["code"]
    body = {"identifier": "081200000002", "code": code, "new_password": BARU}
    assert other.act("/auth/reset/otp", body).status_code == 400  # bukan jalur siswa
    assert other.act("/auth/reset/confirm", body).status_code == 200
    assert other.act("/auth/reset/confirm", body).status_code == 400
    assert other.login("081200000002", BARU).status_code == 200


def test_reset_code_permissions(client, users):
    def ask(who, target):
        client.login(who)
        return client.act(f"/users/{users[target].id}/reset-code").status_code

    assert ask("admin@example.test", "guru2") == 200
    assert ask("admin@example.test", "guru") == 403  # juga mengajar di sekolah lain
    assert ask("admin@example.test", "superadmin") == 403
    assert ask("admin@example.test", "siswaA") == 403
    assert ask("admin@example.test", "admin") == 403
    assert ask("guru@example.test", "ortu") == 403
    assert ask("foundation@example.test", "admin") == 200
    assert ask("foundation@example.test", "guru") == 403
    assert ask("foundation@example.test", "superadmin") == 403
