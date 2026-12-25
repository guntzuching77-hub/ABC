"""RBAC-01..07: matriks hak akses, isolasi sekolah/yayasan, penugasan, dan Ganti Sekolah."""
import re
import uuid

import pytest
from sqlalchemy import select, update

from app.db import SessionLocal
from app.models import AuditLog, Foundation, School, UserRole
from app.rbac import MATRIX, ORDER

WHO = {"superadmin": "superadmin@example.test", "foundation": "foundation@example.test",
       "principal": "kepsek@example.test", "admin": "admin@example.test", "teacher": "guru@example.test",
       "student": "siswa.a@example.test", "parent": "081200000002", "creator": "pembuat@example.test"}


def ids():
    with SessionLocal() as db:
        schools = {s.code: str(s.id) for s in db.scalars(select(School))}
        foundations = {f.code: str(f.id) for f in db.scalars(select(Foundation))}
    return schools, foundations


def signin(client, who):
    """Super Admin memakai 2 langkah; sesi dibuat langsung lewat jalur SKIP_MFA khusus tes."""
    from app import config
    old, config.MFA_SKIP = config.MFA_SKIP, True
    try:
        assert client.login(WHO.get(who, who)).status_code == 200
    finally:
        config.MFA_SKIP = old


def send(client, method, path, json=None):
    token = client.get("/auth/csrf").json()["csrf_token"]
    return client.request(method, path, json=json, headers={"x-csrf-token": token})


# role -> (lihat yayasan, lihat sekolah, buat yayasan, buat sekolah, ubah sekolah sendiri, daftar siswa)
EXPECTED = {
    "superadmin": (200, 200, 201, 201, 200, 403),
    "foundation": (200, 200, 403, 403, 200, 403),
    "principal": (403, 200, 403, 403, 403, 403),
    "admin": (403, 200, 403, 403, 200, 403),
    "teacher": (403, 403, 403, 403, 403, 200),
    "student": (403, 403, 403, 403, 403, 403),
    "parent": (403, 403, 403, 403, 403, 403),
    "creator": (403, 403, 403, 403, 403, 403),
}


@pytest.mark.parametrize("who", EXPECTED)
def test_role_matrix(client, who):
    schools, _ = ids()
    signin(client, who)
    got = (client.get("/foundations").status_code,
           client.get("/schools").status_code,
           send(client, "POST", "/foundations", {"name": "Yayasan Baru", "code": "BARU"}).status_code,
           send(client, "POST", "/schools", {"name": "Sekolah Baru", "code": "BARU"}).status_code,
           send(client, "PATCH", f"/schools/{schools['CONTOH']}", {"name": "Nama Baru"}).status_code,
           client.get("/students").status_code)
    assert got == EXPECTED[who]


def test_matrix_matches_prd():
    assert set(ORDER) == set(MATRIX["activity_log"]) | {"student", "parent"}
    assert "C" not in MATRIX["schools"]["foundation"]          # yayasan tidak bisa membuat sekolah
    assert "U" not in MATRIX["learning_map"].get("school_admin", "")
    assert "student" not in MATRIX["activity_log"] and "parent" not in MATRIX["activity_log"]
    assert not any("D" in c for r, c in MATRIX["users"].items())  # akun tidak pernah dihapus


@pytest.mark.parametrize("who", ["foundation", "admin", "principal"])
def test_changing_id_in_url_is_denied_and_logged(client, who):
    schools, foundations = ids()
    signin(client, who)
    assert schools["LUAR"] not in {s["id"] for s in client.get("/schools").json()}
    for target in (schools["LUAR"], str(uuid.uuid4())):  # sekolah lain dan yang tidak ada: jawaban sama
        assert client.get(f"/schools/{target}").status_code == 403
        assert send(client, "PATCH", f"/schools/{target}", {"name": "Dibajak"}).status_code == 403
    assert send(client, "PATCH", f"/foundations/{foundations['LAIN']}", {"name": "Dibajak"}).status_code == 403
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog.id).where(AuditLog.result == "denied", AuditLog.action == "read_school"))
        assert db.get(School, uuid.UUID(schools["LUAR"])).name.startswith("Sekolah Luar")


def test_visible_schools_per_role(client):
    def codes(who):
        signin(client, who)
        return sorted(s["code"] for s in client.get("/schools").json())

    assert codes("superadmin") == ["CONTOH", "CONTOH2", "LUAR"]
    assert codes("foundation") == ["CONTOH", "CONTOH2"]
    assert codes("yayasan.lain@example.test") == []
    assert codes("admin") == ["CONTOH"]
    assert codes("admin.lain@example.test") == ["LUAR"]


def test_only_super_admin_changes_status(client):
    schools, _ = ids()
    for who in ("foundation", "admin"):
        signin(client, who)
        assert send(client, "PATCH", f"/schools/{schools['CONTOH']}", {"status": "inactive"}).status_code == 403
    signin(client, "admin")
    assert send(client, "PATCH", f"/schools/{schools['CONTOH']}", {"foundation_id": None}).status_code == 403


def test_inactive_school_or_foundation_removes_access(client):
    signin(client, "admin")
    assert client.get("/schools").status_code == 200
    with SessionLocal() as db:
        db.execute(update(School).where(School.code == "CONTOH").values(status="inactive"))
        db.commit()
    assert client.get("/schools").status_code == 403
    signin(client, "foundation")
    with SessionLocal() as db:
        db.execute(update(Foundation).values(status="inactive"))
        db.commit()
    assert client.get("/schools").status_code == 403


def test_switch_school_changes_students_and_rights(client, users):
    schools, _ = ids()
    signin(client, "teacher")
    me = client.get("/auth/me").json()
    assert [s["name"] for s in me["schools"]] == ["Sekolah Contoh", "Sekolah Contoh Dua"]
    assert me["active_school_id"] == schools["CONTOH"]
    assert client.act(f"/students/{users['siswaD'].id}/reset-otp").status_code == 403
    assert client.act("/auth/switch-school", {"school_id": schools["CONTOH2"]}).status_code == 200
    assert [s["name"] for s in client.get("/students").json()] == ["Siswa Contoh D"]
    assert client.act(f"/students/{users['siswaD'].id}/reset-otp").status_code == 200
    assert client.act(f"/students/{users['siswaA'].id}/reset-otp").status_code == 403
    assert client.act("/auth/switch-school", {"school_id": schools["LUAR"]}).status_code == 403


def test_different_role_per_school(client, users):
    """Satu akun: guru di sekolah pertama, admin di sekolah kedua."""
    schools, _ = ids()
    with SessionLocal() as db:
        db.add(UserRole(user_id=users["guru2"].id, role="school_admin", school_id=uuid.UUID(schools["CONTOH2"])))
        db.commit()
    signin(client, "guru2@example.test")
    assert client.get("/schools").status_code == 403
    client.act("/auth/switch-school", {"school_id": schools["CONTOH2"]})
    assert [s["code"] for s in client.get("/schools").json()] == ["CONTOH2"]
    assert client.get("/students").status_code == 403


def test_reset_code_stays_inside_foundation(client, users):
    signin(client, "foundation")
    assert client.act(f"/users/{users['adminLuar'].id}/reset-code").status_code == 403
    signin(client, "yayasan.lain@example.test")
    assert client.act(f"/users/{users['admin'].id}/reset-code").status_code == 403


def test_duplicate_code(client):
    signin(client, "superadmin")
    assert send(client, "POST", "/schools", {"name": "Kembar", "code": "contoh"}).status_code == 409


PUBLIC = {"/branding/{subdomain}", "/branding/{subdomain}/logo",  # identitas di halaman masuk
          "/health", "/tls/allowed",  # Caddy; ditutup dari luar
          "/auth/csrf", "/auth/login", "/auth/reset/otp", "/auth/reset/request", "/auth/reset/confirm"}


def test_every_other_endpoint_requires_login(client):
    """Default ditolak: endpoint baru yang lupa dijaga akan membuat tes ini gagal."""
    checked = 0
    for path, methods in client.get("/openapi.json").json()["paths"].items():
        if path in PUBLIC or path.startswith("/auth/mfa/"):
            continue
        url = re.sub(r"\{\w+\}", str(uuid.uuid4()), path)
        for method in methods:
            body = {"name": "xxx", "code": "xx", "school_id": str(uuid.uuid4()),
                    "current_password": "x", "new_password": "x" * 10, "granted": True,
                    "student_id": str(uuid.uuid4()), "user_id": str(uuid.uuid4()), "kind": "student",
                    "role": "student", "grade": 1}
            if method == "patch":
                body = {"name": "xxx"}
            status = send(client, method.upper(), url, None if method == "get" else body).status_code
            assert status == 401, (method, path, status)
            checked += 1
    assert checked >= 12
