"""Sprint 3 (USR-01..08) dan Sprint 4 (SEC-01..04)."""
import io
import uuid

from openpyxl import Workbook, load_workbook
from sqlalchemy import select

from app.db import SessionLocal
from app.models import AuditLog, ClassStudent, School, UserRole

from .conftest import level
from .test_rbac import send, signin


def school(code="CONTOH"):
    with SessionLocal() as db:
        return str(db.scalar(select(School.id).where(School.code == code)))


def new(client, **data):
    data.setdefault("name", "Orang Baru")
    data.setdefault("school_id", school())
    return send(client, "POST", "/users", data)


def test_admin_creates_user_who_must_change_password(client, other):
    signin(client, "admin")
    made = new(client, role="teacher", email="Baru@Example.test", phone="0812-9999-0000")
    assert made.status_code == 201 and made.json()["email"] == "baru@example.test"
    temp = made.json()["temporary_password"]
    assert other.login("baru@example.test", temp).status_code == 200
    assert other.get("/auth/me").json()["must_change_password"] is True
    assert other.get("/students").json()["detail"] == "must_change_password"
    assert other.act("/auth/password", {"current_password": temp, "new_password": temp}).status_code == 400
    assert other.act("/auth/password", {"current_password": temp, "new_password": "rahasia-baru-1"}).status_code == 200
    assert other.get("/students").status_code == 200
    assert new(client, role="teacher", email="baru@example.test").status_code == 409
    assert new(client, role="teacher").status_code == 422          # guru wajib punya kontak
    student = new(client, role="student")                          # siswa tanpa email: email fiktif
    assert student.json()["email"].endswith("@siswa.etale.invalid")
    with SessionLocal() as db:
        text = " ".join(str(r.detail) for r in db.scalars(select(AuditLog)))
        assert temp not in text and "rahasia-baru-1" not in text


def test_who_may_create_which_role(client):
    def status(who, role, code="CONTOH"):
        signin(client, who)
        return new(client, role=role, email=f"{uuid.uuid4().hex}@example.test", school_id=school(code)).status_code

    assert status("admin", "teacher") == 201
    assert status("admin", "principal") == 403
    assert status("admin", "teacher", "LUAR") == 403
    assert status("foundation", "school_admin", "CONTOH2") == 201
    assert status("foundation", "school_admin", "LUAR") == 403
    assert status("foundation", "foundation") == 403
    for who in ("teacher", "principal", "student", "parent"):
        assert status(who, "student") == 403


def test_limited_admin_cannot_raise_own_rights(client, other, users):
    signin(client, "admin")
    made = new(client, role="school_admin", email="terbatas@example.test", limits=["teacher", "student"]).json()
    other.login("terbatas@example.test", made["temporary_password"])
    other.act("/auth/password", {"current_password": made["temporary_password"], "new_password": "rahasia-baru-1"})
    assert new(other, role="teacher", email="t@example.test").status_code == 201
    assert new(other, role="parent", email="p@example.test").status_code == 403
    assert new(other, role="school_admin", email="s@example.test").status_code == 403
    assert send(other, "PATCH", f"/users/{made['id']}", {"name": "Saya Penuh"}).status_code == 403
    assert send(other, "PATCH", f"/users/{users['admin'].id}", {"status": "inactive"}).status_code == 403
    assert send(other, "POST", f"/users/{users['ortu'].id}/reset-code").status_code == 403


def test_deactivate_ends_session_and_multi_school_protected(client, other, users):
    other.login("guru2@example.test")
    signin(client, "admin")
    assert send(client, "PATCH", f"/users/{users['guru2'].id}", {"status": "inactive"}).status_code == 200
    assert other.get("/auth/me").status_code == 401
    assert other.login("guru2@example.test").status_code == 401
    # guru juga mengajar di sekolah lain, admin satu sekolah tidak boleh mengubah akunnya
    assert send(client, "PATCH", f"/users/{users['guru'].id}", {"status": "inactive"}).status_code == 403
    for target in ("adminLuar", "superadmin", "foundation", "admin"):
        assert send(client, "PATCH", f"/users/{users[target].id}", {"status": "inactive"}).status_code == 403


def test_list_scope_search_paging(client):
    signin(client, "admin")
    body = client.get("/users").json()
    names = [u["name"] for u in body["items"]]
    assert body["size"] == 20 and names == sorted(names, key=str.lower) and "Admin Sekolah Lain" not in names
    assert [u["name"] for u in client.get("/users?q=siswa.a@").json()["items"]] == ["Siswa Contoh A"]
    assert client.get("/users?size=33").status_code == 422
    assert client.get(f"/users?school_id={school('LUAR')}").json()["total"] == 0
    signin(client, "teacher")
    assert client.get("/users").status_code == 403


def test_super_admin_sees_no_personal_data(client, users):
    signin(client, "superadmin")
    body = client.get("/users?size=100").json()
    others = [u for u in body["items"] if u["id"] != str(users["superadmin"].id)]
    assert all(u["name"].startswith("User-") and u["email"] is None and u["phone"] is None for u in others)
    assert client.get("/users?q=Siswa").json()["total"] == 0  # tidak bisa menebak lewat pencarian
    send(client, "PATCH", f"/users/{users['guru2'].id}", {"name": "Nama Rahasia"})
    text = client.get("/logs").text
    assert "Nama Rahasia" not in text and "Guru Lain" not in text and "guru2@" not in text
    assert client.get("/logs?user=Guru").json()["total"] == client.get("/logs").json()["total"]


def test_assignment_changes_access_and_keeps_history(client, other, users):
    signin(client, "admin")
    rooms = client.get("/classes").json()
    room = rooms[0]["id"]
    other.login("guru2@example.test")
    assert other.get("/students").json() == []
    body = {"user_id": str(users["guru2"].id), "kind": "teacher"}
    assert send(client, "POST", f"/classes/{room}/members", body).status_code == 200
    assert len(other.get("/students").json()) == 3
    assert send(client, "POST", f"/classes/{room}/members/end", body).status_code == 200
    assert other.get("/students").json() == []
    # pindah kelas: keanggotaan lama ditutup, tidak dihapus
    second = send(client, "POST", "/classes", {"name": "8B", "grade": 8, "level_id": level("SMP")}).json()["id"]
    student = {"user_id": str(users["siswaA"].id), "kind": "student"}
    assert send(client, "POST", f"/classes/{second}/members", student).status_code == 200
    with SessionLocal() as db:
        rows = list(db.scalars(select(ClassStudent).where(ClassStudent.user_id == users["siswaA"].id)))
    assert len(rows) == 2 and sum(r.ended_at is None for r in rows) == 1
    bad = {"user_id": str(users["siswaD"].id), "kind": "student"}
    assert send(client, "POST", f"/classes/{second}/members", bad).status_code == 403
    signin(client, "admin.lain@example.test")
    assert send(client, "POST", f"/classes/{room}/members", student).status_code == 403


def test_parent_sees_only_own_child_and_consent(client, users):
    signin(client, "parent")
    assert [c["name"] for c in client.get("/children").json()] == ["Siswa Contoh A"]
    a, b = users["siswaA"].id, users["siswaB"].id
    assert send(client, "POST", f"/users/{b}/consent", {"granted": True}).status_code == 403
    assert client.get(f"/users/{b}/consent").status_code == 403
    done = send(client, "POST", f"/users/{a}/consent", {"granted": True}).json()["consent"]
    assert done["granted"] is True and done["at"]
    assert send(client, "POST", f"/users/{a}/consent", {"granted": False}).json()["consent"]["granted"] is False
    signin(client, "admin")
    assert send(client, "POST", f"/users/{b}/consent", {"granted": True}).status_code == 200
    assert send(client, "POST", f"/users/{users['ortu'].id}/children", {"student_id": str(b)}).status_code == 200
    signin(client, "parent")
    assert len(client.get("/children").json()) == 2


def test_transfer_student(client, other, users):
    path = f"/users/{users['siswaA'].id}/transfer"
    signin(client, "admin")
    assert send(client, "POST", path, {"school_id": school("CONTOH2")}).status_code == 403
    signin(client, "foundation")
    assert send(client, "POST", path, {"school_id": school("LUAR")}).status_code == 403
    other.login("siswa.a@example.test")
    assert send(client, "POST", path, {"school_id": school("CONTOH2")}).status_code == 200
    assert other.get("/auth/me").status_code == 401
    other.login("guru@example.test")
    assert "Siswa Contoh A" not in other.get("/students").text
    with SessionLocal() as db:
        roles = list(db.scalars(select(UserRole).where(UserRole.user_id == users["siswaA"].id)))
        assert len(roles) == 1 and str(roles[0].school_id) == school("CONTOH2")
        assert db.scalar(select(ClassStudent).where(ClassStudent.user_id == users["siswaA"].id)).ended_at
    signin(client, "foundation")
    again = send(client, "POST", f"/users/{users['siswaA'].id}/roles", {"role": "student", "school_id": school()})
    assert again.status_code == 409


def upload(client, rows, code="CONTOH"):
    book = Workbook()
    for row in rows:
        book.active.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    token = client.get("/auth/csrf").json()["csrf_token"]
    return client.post(f"/users/import?school_id={school(code)}", files={"file": ("a.xlsx", buffer.getvalue())},
                       headers={"x-csrf-token": token})


def test_import_template_can_be_uploaded(client, users):
    signin(client, "admin")
    got = client.get("/users/import/template")
    book = load_workbook(io.BytesIO(got.content))
    assert [c.value for c in book.worksheets[0][1]] == ["nama", "role", "email", "hp"] and book.worksheets[0].max_row == 1
    assert "student" in [c.value for c in book.worksheets[2]["A"]] and "foundation" not in [c.value for c in book.worksheets[2]["A"]]
    done = client.post(f"/users/import?school_id={school()}", files={"file": ("a.xlsx", got.content)},
                       headers={"x-csrf-token": client.get("/auth/csrf").json()["csrf_token"]})
    assert done.status_code == 200 and done.json() == {"created": [], "errors": []}
    signin(client, "student")
    assert client.get("/users/import/template").status_code == 403


def test_import_excel(client):
    signin(client, "admin")
    result = upload(client, [["Nama", "Role", "Email", "HP"], ["Satu Baru", "student", None, None],
                             ["Dua Baru", "teacher", "dua@example.test", None], ["Jahat", "super_admin", "x@example.test", None],
                             ["Kepala", "principal", "k@example.test", None], ["Kembar", "teacher", "guru@example.test", None],
                             ["T", "student", None, None]]).json()
    assert [c["row"] for c in result["created"]] == [2, 3]
    assert [(e["row"], e["error"]) for e in result["errors"]] == [
        (4, "role_not_allowed"), (5, "role_not_allowed"), (6, "contact_taken"), (7, "bad_name")]
    assert upload(client, [["Nama"]]).status_code == 422
    assert upload(client, [["Nama", "Role"]], "LUAR").status_code == 403
    token = client.get("/auth/csrf").json()["csrf_token"]
    junk = client.post(f"/users/import?school_id={school()}", files={"file": ("a.xlsx", b"bukan excel")},
                       headers={"x-csrf-token": token})
    assert junk.status_code == 422


def test_logs_are_scoped(client, other, users):
    other.login("admin.lain@example.test")
    other.login("siswa.a@example.test")
    other.login("guru2@example.test")

    def actors(who):
        signin(client, who)
        body = client.get("/logs").json()
        assert body["size"] == 20
        return {i["actor"] for i in body["items"]} | {i["object"] for i in body["items"]}

    assert "Admin Sekolah Lain" not in actors("admin")
    assert "Admin Sekolah Lain" in actors("admin.lain@example.test")
    seen = actors("teacher")
    assert "Siswa Contoh A" in seen and "Guru Lain" not in seen
    for who in ("student", "parent"):
        signin(client, who)
        assert client.get("/logs").status_code == 403
    signin(client, "admin")
    assert client.get("/logs?date_from=2000-01-01&date_to=2000-01-02").json()["total"] == 0
    assert client.get("/logs?action=login&role=teacher").json()["total"] >= 1
