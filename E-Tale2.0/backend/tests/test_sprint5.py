"""Sprint 5 (ORG-01..08): jenjang, kenaikan kelas, Excel, pengaturan, identitas, pindah yayasan, profil, dashboard."""
import io

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import select

from app.db import SessionLocal
from app.models import AuditLog, Foundation, School, SchoolClass

from .conftest import level
from .test_rbac import ids, send, signin

PDF = b"%PDF-1.4 contoh"


def attach(client, path, content, name="file.xlsx"):
    token = client.get("/auth/csrf").json()["csrf_token"]
    return client.post(path, files={"file": (name, content)}, headers={"x-csrf-token": token})


def sheet(rows, members=None):
    book = Workbook()
    for row in rows:
        book.active.append(row)
    if members:
        extra = book.create_sheet("Anggota")
        for row in members:
            extra.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def room(client, name, grade=8, code="SMP"):
    made = send(client, "POST", "/classes", {"name": name, "grade": grade, "level_id": level(code)})
    assert made.status_code == 201, made.text
    return made.json()


def denied(action):
    with SessionLocal() as db:
        return db.scalar(select(AuditLog).where(AuditLog.action == action, AuditLog.result == "denied")) is not None


# --- ORG-01 ---
def test_only_super_admin_manages_levels(client, other):
    signin(client, "superadmin")
    new = send(client, "POST", "/levels", {"code": "s1", "name": "Sarjana"})
    assert new.status_code == 201 and new.json()["code"] == "S1" and new.json()["grade_from"] is None
    assert send(client, "POST", "/levels", {"code": "S1", "name": "Lagi"}).json()["detail"] == "code_taken"
    for bad in ({"grade_from": 5}, {"grade_from": 9, "grade_to": 7}, {"grade_from": 1, "grade_to": 13}):
        assert send(client, "POST", "/levels", {"code": "X", "name": "Salah", **bad}).status_code == 422
    signin(other, "admin")
    assert {"SD", "SMP", "S1"} <= {r["code"] for r in other.get("/levels").json()}
    assert send(other, "POST", "/levels", {"code": "X", "name": "Baru"}).status_code == 403
    for method, path, body in (("PATCH", "", {"name": "Ubah"}), ("POST", "/status", {"status": "inactive"}),
                               ("DELETE", "", None)):
        assert send(other, method, f"/levels/{new.json()['id']}{path}", body).status_code == 403
    assert send(client, "DELETE", f"/levels/{new.json()['id']}").status_code == 204


def test_level_in_use_is_protected_and_inactive_not_offered(client, other):
    signin(client, "superadmin")
    signin(other, "admin")
    smp, s1 = level("SMP"), send(client, "POST", "/levels", {"code": "S1", "name": "Sarjana"}).json()["id"]
    assert send(client, "DELETE", f"/levels/{smp}").json()["detail"] == "in_use"
    assert send(client, "PATCH", f"/levels/{smp}", {"name": "SMP", "grade_from": 8, "grade_to": 9}).json()[
        "detail"] == "level_has_classes"
    # grade harus cocok dengan jenjang; jenjang tanpa grade tidak memakai grade
    def make(name, level_id, grade):
        return send(other, "POST", "/classes", {"name": name, "level_id": level_id, "grade": grade})
    assert make("X1", smp, 10).json()["detail"] == "bad_grade"
    assert make("X2", smp, None).json()["detail"] == "bad_grade"
    assert make("X3", s1, None).status_code == 201 and make("X4", s1, 1).json()["detail"] == "bad_grade"
    assert send(client, "POST", f"/levels/{smp}/status", {"status": "inactive"}).json()["status"] == "inactive"
    assert make("X5", smp, 7).json()["detail"] == "bad_level"
    old = next(c for c in other.get("/classes").json() if c["name"] == "CONTOH 7A")  # kelas lama tetap bisa diubah
    assert send(other, "PATCH", f"/classes/{old['id']}", {"name": "7A", "grade": 7, "level_id": smp}).status_code == 200


# --- ORG-02 ---
def test_promotion_moves_whole_school_at_once_and_keeps_history(client, users):
    signin(client, "admin")
    seven = next(c for c in client.get("/classes").json() if c["name"] == "CONTOH 7A")
    eight, nine = room(client, "8A"), room(client, "9A", 9)
    a, b, c = (str(users[k].id) for k in ("siswaA", "siswaB", "siswaC"))
    send(client, "POST", f"/classes/{eight['id']}/members", {"user_id": c, "kind": "student"})
    done = send(client, "POST", "/classes/promote", {"moves": [
        {"from_id": seven["id"], "to_id": eight["id"], "student_ids": [a]},   # siswa B tinggal kelas
        {"from_id": eight["id"], "to_id": nine["id"], "student_ids": [c]}]})
    assert done.json() == {"moved": 2, "left": 0}
    now = {r["name"]: {s["id"] for s in r["students"]} for r in client.get("/classes").json()}
    assert (now["CONTOH 7A"], now["8A"], now["9A"]) == ({b}, {a}, {c})
    out = send(client, "POST", "/classes/promote", {"moves": [{"from_id": nine["id"], "student_ids": [c]}]})
    assert out.json() == {"moved": 0, "left": 1}
    names = [h["name"] for h in client.get(f"/users/{c}/profile").json()["classes"]]
    assert set(names) == {"9A", "8A", "CONTOH 7A"} and len(names) == 3


def test_promotion_is_all_or_nothing_and_scoped(client, other, users):
    signin(client, "admin")
    seven = next(c for c in client.get("/classes").json() if c["name"] == "CONTOH 7A")
    eight = room(client, "8A")
    a, b, d = (str(users[k].id) for k in ("siswaA", "siswaB", "siswaD"))
    move = {"from_id": seven["id"], "to_id": eight["id"]}
    stale = send(client, "POST", "/classes/promote", {"moves": [{**move, "student_ids": [a, d]}]})
    assert stale.status_code == 409
    twice = send(client, "POST", "/classes/promote", {"moves": [{**move, "student_ids": [a, a]}]})
    assert twice.status_code == 422
    with SessionLocal() as db:
        foreign = str(db.scalar(select(SchoolClass.id).where(SchoolClass.name == "CONTOH2 7A")))
    assert send(client, "POST", "/classes/promote", {"moves": [{**move, "to_id": foreign, "student_ids": [a]}]}).status_code == 403
    assert a in {s["id"] for s in client.get("/classes").json()[0]["students"]}
    for who in ("teacher", "principal", "foundation", "student"):
        signin(other, who)
        assert send(other, "POST", "/classes/promote", {"moves": [{**move, "student_ids": [a]}]}).status_code == 403, who


# --- ORG-03 ---
def test_export_then_import_round_trip(client, other):
    signin(client, "admin")
    room(client, "=1+1")
    got = client.get("/classes/export")
    book = load_workbook(io.BytesIO(got.content))
    assert [c.value for c in book["Kelas"][1]] == ["kode", "nama", "jenjang", "grade"]
    names = {r[1].value: r[1].data_type for r in book["Kelas"].iter_rows(min_row=2)}
    assert set(names) == {"CONTOH 7A", "=1+1"} and names["=1+1"] == "s"  # bukan rumus, dan tanpa sekolah lain
    again = attach(client, "/classes/import", got.content).json()
    assert again == {"created": 0, "updated": 0, "assigned": 0, "errors": []}
    signin(other, "teacher")
    mine = load_workbook(io.BytesIO(other.get("/classes/export").content))
    assert [r[1].value for r in mine["Kelas"].iter_rows(min_row=2)] == ["CONTOH 7A"]
    assert attach(other, "/classes/import", got.content).status_code == 403
    signin(other, "superadmin")  # nama siswa tidak boleh bocor ke Super Admin
    assert other.get("/classes/export").status_code == 403


def test_import_reports_bad_rows_and_saves_good_ones(client, users):
    signin(client, "admin")
    seven = next(c for c in client.get("/classes").json() if c["name"] == "CONTOH 7A")
    content = sheet(
        [["Nama", "Jenjang", "Grade", "Kode"], ["8B", "smp", 8.0, None], ["8B", "SMP", 8, None], ["9B", "SMP", 10, None],
         ["9C", "XYZ", 9, None], ["7 Baru", "SMP", 7, seven["code"]], ["9D", "SMP", 9, "KLS-9999X"], ["9E", "SMP", "abc", None]],
        [["kelas", "peran", "kode_user"], ["8B", "student", users["siswaA"].code], ["8B", "teacher", users["guru2"].code],
         ["8B", "student", users["siswaD"].code], ["Tidak Ada", "student", users["siswaB"].code],
         ["7 Baru", "student", users["siswaA"].code]])
    done = attach(client, "/classes/import", content).json()
    assert (done["created"], done["updated"], done["assigned"]) == (1, 1, 2)
    assert [(e["sheet"], e["row"], e["error"]) for e in done["errors"]] == [
        ("Kelas", 3, "name_taken"), ("Kelas", 4, "bad_grade"), ("Kelas", 5, "bad_level"),
        ("Kelas", 7, "class_not_found"), ("Kelas", 8, "bad_grade"),
        ("Anggota", 4, "user_not_found"), ("Anggota", 5, "class_not_found"), ("Anggota", 6, "two_classes")]
    now = {r["name"]: r for r in client.get("/classes").json()}
    assert set(now) == {"8B", "7 Baru"} and [s["id"] for s in now["8B"]["students"]] == [str(users["siswaA"].id)]
    assert attach(client, "/classes/import", b"bukan excel").json()["detail"] == "bad_file"
    assert attach(client, "/classes/import", sheet([["nama"], ["8C"]])).json()["detail"] == "bad_columns"


# --- ORG-04 ---
def test_settings_defaults_and_who_may_change_what(client, other):
    schools, _ = ids()
    path = f"/schools/{schools['CONTOH']}/settings"
    signin(client, "admin")
    assert client.get(path).json() == {"teacher_materials": False, "assessment_repeats": 1, "selling": "package",
                                       "shared_teacher": "each", "fee_cycle": "monthly", "fee_skills": ""}
    done = send(client, "PATCH", path, {"teacher_materials": True, "assessment_repeats": 3, "selling": "package"})
    assert done.json()["teacher_materials"] is True and client.get(path).json()["assessment_repeats"] == 3
    for billing in ({"selling": "skill"}, {"shared_teacher": "once"}):
        assert send(client, "PATCH", path, billing).status_code == 403
    for bad in ({"assessment_repeats": 0}, {"assessment_repeats": 11}, {"selling": "x"}, {"lain": 1}):
        assert send(client, "PATCH", path, bad).status_code == 422
    assert client.get(f"/schools/{schools['LUAR']}/settings").status_code == 403
    signin(other, "principal")
    assert other.get(path).status_code == 200
    assert send(other, "PATCH", path, {"assessment_repeats": 2}).status_code == 403
    signin(other, "superadmin")
    assert send(other, "PATCH", path, {"selling": "skill", "shared_teacher": "once"}).json()["selling"] == "skill"
    with SessionLocal() as db:
        logged = db.scalars(select(AuditLog).where(AuditLog.action == "update_settings", AuditLog.result == "ok",
                                                  AuditLog.school_id == schools["CONTOH"])  # log tes lain tidak terhapus
                            .order_by(AuditLog.time)).all()
    assert logged[0].detail["before"] == {"teacher_materials": False, "assessment_repeats": 1}


# --- ORG-05 ---
def test_school_identity_by_subdomain(client, other):
    schools, _ = ids()
    path = f"/schools/{schools['CONTOH']}"
    signin(client, "admin")
    assert send(client, "PATCH", path, {"color": "#0f766e"}).json()["color"] == "#0f766e"
    assert send(client, "PATCH", path, {"color": "red;}"}).status_code == 422
    assert send(client, "PATCH", path, {"subdomain": "contoh"}).status_code == 403  # hanya Super Admin
    assert send(client, "PATCH", path, {"name": "Sekolah Contoh", "subdomain": None}).status_code == 200  # tidak berubah
    signin(other, "superadmin")
    assert send(other, "PATCH", path, {"subdomain": "contoh"}).json()["subdomain"] == "contoh"
    assert send(other, "PATCH", f"/schools/{schools['LUAR']}", {"subdomain": "contoh"}).json()["detail"] == "subdomain_taken"
    for bad in ("www", "-a-", "A B", "ab.cd", "x"):
        assert send(other, "PATCH", path, {"subdomain": bad}).status_code == 422, bad
    client.cookies.clear()  # halaman masuk: belum login
    seen = client.get("/branding/contoh").json()
    assert set(seen) == {"school_id", "name", "color", "has_logo", "version"} and seen["color"] == "#0f766e"
    assert client.get("/branding/contoh/logo").status_code == 404 and client.get("/branding/tidakada").status_code == 404
    send(other, "PATCH", path, {"status": "inactive"})
    assert client.get("/branding/contoh").status_code == 404
    assert client.get("/my-school").status_code == 401


def test_every_school_user_sees_own_school_identity(client):
    for who in ("student", "teacher", "parent"):
        signin(client, who)
        assert client.get("/my-school").json()["name"] == "Sekolah Contoh"
    signin(client, "foundation")
    assert client.get("/my-school").json() is None


# --- ORG-06 ---
def test_transfer_needs_both_sides_then_access_moves(client, other):
    schools, _ = ids()
    school = schools["CONTOH"]
    signin(client, "foundation")
    signin(other, "yayasan.lain@example.test")
    assert other.get("/transfers").json() == [] and other.get("/schools").json() == []
    assert send(other, "POST", "/transfers", {"school_id": school, "to_code": "LAIN"}).status_code == 403
    assert send(client, "POST", "/transfers", {"school_id": school, "to_code": "XX"}).json()["detail"] == "foundation_not_found"
    assert send(client, "POST", "/transfers", {"school_id": school, "to_code": "CONTOH"}).json()["detail"] == "same_foundation"
    made = send(client, "POST", "/transfers", {"school_id": school, "to_code": "lain", "note": "Merger"}).json()
    assert made["from_at"] and not made["to_at"] and made["can_approve"] is False
    assert send(client, "POST", "/transfers", {"school_id": school, "to_code": "LAIN"}).json()["detail"] == "transfer_pending"
    assert send(client, "POST", f"/transfers/{made['id']}/approve").json()["status"] == "pending"  # pihak asal saja
    assert len(client.get("/schools").json()) == 2 and other.get("/schools").json() == []
    done = send(other, "POST", f"/transfers/{made['id']}/approve").json()
    assert done["status"] == "approved"
    assert [s["code"] for s in client.get("/schools").json()] == ["CONTOH2"]
    assert [s["code"] for s in other.get("/schools").json()] == ["CONTOH"]
    assert other.get("/users").json()["total"] > 0
    assert send(client, "POST", f"/transfers/{made['id']}/cancel").json()["detail"] == "transfer_closed"


def test_super_admin_requests_but_cannot_approve(client, other):
    schools, _ = ids()
    signin(client, "superadmin")
    made = send(client, "POST", "/transfers", {"school_id": schools["CONTOH"], "to_code": "LAIN"}).json()
    assert made["from_at"] is None and made["to_at"] is None
    assert send(client, "POST", f"/transfers/{made['id']}/approve").status_code == 403 and denied("approve_transfer")
    signin(other, "yayasan.lain@example.test")
    assert send(other, "POST", f"/transfers/{made['id']}/approve").json()["status"] == "pending"
    signin(other, "foundation")
    assert send(other, "POST", f"/transfers/{made['id']}/reject", {"reason": "Belum siap"}).json()["status"] == "rejected"
    with SessionLocal() as db:
        assert db.scalar(select(School).where(School.code == "CONTOH")).foundation_id == _id("CONTOH")


def _id(code):
    with SessionLocal() as db:
        return db.scalar(select(Foundation.id).where(Foundation.code == code))


def test_independent_school_is_represented_by_full_admin(client, other):
    schools, _ = ids()
    signin(client, "admin.lain@example.test")
    assert client.get("/auth/me").json()["permissions"]["transfers"]
    made = send(client, "POST", "/transfers", {"school_id": schools["LUAR"], "to_code": "LAIN"}).json()
    assert made["from_name"] is None and made["from_at"]
    signin(other, "admin")  # sekolahnya punya yayasan, jadi tidak mewakili siapa pun
    assert other.get("/transfers").status_code == 403 and "transfers" not in other.get("/auth/me").json()["permissions"]
    assert send(other, "POST", f"/transfers/{made['id']}/approve").status_code == 403
    assert send(client, "POST", f"/transfers/{made['id']}/cancel").json()["status"] == "cancelled"
    assert send(client, "POST", "/transfers", {"school_id": schools["LUAR"], "to_code": "LAIN"}).status_code == 201


# --- ORG-07 ---
def test_student_profile_who_reads_and_who_writes(client, other, users):
    a, c = str(users["siswaA"].id), str(users["siswaC"].id)
    data = {"nisn": "0012345678", "gender": "P", "birth_date": "2013-05-06", "toefl_type": "Junior", "toefl_score": 745}
    signin(client, "admin")
    done = send(client, "PATCH", f"/users/{a}/profile", data).json()
    assert done["nisn"] == "0012345678" and done["toefl_score"] == 745 and done["classes"][0]["level"] == "SMP"
    assert send(client, "PATCH", f"/users/{c}/profile", {"nisn": "0012345678"}).json()["detail"] == "nisn_taken"
    for bad in ({"nisn": "12"}, {"birth_date": "2999-01-01"}, {"gender": "X"}, {"toefl_score": 1000}, {"name": "x"}):
        assert send(client, "PATCH", f"/users/{a}/profile", bad).status_code == 422, bad
    assert send(client, "PATCH", f"/users/{users['guru2'].id}/profile", {"gender": "L"}).status_code == 403
    expect = {"student": 200, "teacher": 200, "parent": 200, "principal": 200, "foundation": 200, "superadmin": 403,
              "guru2@example.test": 403, "siswa.c@example.test": 403, "admin.lain@example.test": 403, "creator": 403}
    for who, status in expect.items():
        signin(other, who)
        assert other.get(f"/users/{a}/profile").status_code == status, who
        if who in ("student", "teacher", "parent", "superadmin", "admin.lain@example.test"):
            assert send(other, "PATCH", f"/users/{a}/profile", {"gender": "L"}).status_code == 403, who
    signin(other, "student")
    assert other.get("/profile").json()["nisn"] == "0012345678"
    with SessionLocal() as db:
        assert "0012345678" not in " ".join(str(r.detail) for r in db.scalars(select(AuditLog)))


def test_toefl_certificate(client, other, users):
    path = f"/users/{users['siswaA'].id}/certificate"
    signin(client, "admin")
    assert client.get(path).status_code == 404
    assert attach(client, path, b"<html>", "a.pdf").json()["detail"] == "bad_certificate"
    assert attach(client, path, PDF + b"0" * 2_200_000).json()["detail"] == "certificate_too_big"
    assert attach(client, path, PDF).json()["has_certificate"] is True
    signin(other, "parent")
    got = other.get(path)
    assert got.content == PDF and got.headers["content-disposition"].startswith("attachment")
    signin(other, "superadmin")
    assert other.get(path).status_code == 403
    assert send(client, "DELETE", path).json()["has_certificate"] is False


def test_phone_only_student_gets_fictional_email_and_logs_in_by_phone(client, other):
    signin(client, "admin")
    schools, _ = ids()
    made = send(client, "POST", "/users", {"name": "Siswa HP", "role": "student", "phone": "081299990000",
                                           "school_id": schools["CONTOH"]}).json()
    assert made["email"].endswith("@siswa.etale.invalid") and made["login"] == "6281299990000"
    assert other.login("081299990000", made["temporary_password"]).status_code == 200


# --- ORG-08 ---
def test_dashboard_counts_follow_scope(client, users):
    signin(client, "superadmin")
    full = client.get("/dashboard").json()
    assert (full["foundations"], full["schools"], full["teachers"], full["students"]) == (2, 3, 2, 4)
    assert full["users"] == 14 and "Siswa" not in str(full)
    signin(client, "foundation")
    mine = client.get("/dashboard").json()
    # guru mengajar di dua sekolah tetapi satu orang
    assert (mine["foundations"], mine["schools"], mine["teachers"], mine["students"], mine["users"]) == (1, 2, 2, 4, 9)
    assert {s["code"]: (s["teacher"], s["student"], s["classes"]) for s in mine["per_school"]} == {
        "CONTOH": (2, 3, 1), "CONTOH2": (1, 1, 1)}


@pytest.mark.parametrize("who", ["principal", "admin", "teacher", "student", "parent", "creator"])
def test_dashboard_denied_for_others(client, who):
    signin(client, who)
    assert client.get("/dashboard").status_code == 403


def test_teacher_loses_profile_access_after_promotion(client, other, users):
    a = str(users["siswaA"].id)
    signin(client, "admin")
    signin(other, "teacher")
    assert other.get(f"/users/{a}/profile").status_code == 200
    seven = next(c for c in client.get("/classes").json() if c["name"] == "CONTOH 7A")
    eight = room(client, "8A")
    send(client, "POST", "/classes/promote", {"moves": [{"from_id": seven["id"], "to_id": eight["id"], "student_ids": [a]}]})
    assert other.get(f"/users/{a}/profile").status_code == 403


def test_reject_needs_reason_and_only_the_other_side(client, other):
    signin(client, "foundation")  # yayasan asal mengajukan; ia tidak boleh menolak permintaannya sendiri
    schools = {s["code"]: s["id"] for s in client.get("/schools").json()}
    made = send(client, "POST", "/transfers", {"school_id": schools["CONTOH"], "to_code": "LAIN"}).json()
    assert send(client, "POST", f"/transfers/{made['id']}/reject", {"reason": "Tidak jadi"}).status_code == 403
    signin(other, "yayasan.lain@example.test")
    assert send(other, "POST", f"/transfers/{made['id']}/reject", {}).status_code == 422
    assert send(other, "POST", f"/transfers/{made['id']}/reject", {"reason": "  "}).status_code == 422
    rejected = send(other, "POST", f"/transfers/{made['id']}/reject", {"reason": " Sekolah belum siap "}).json()
    assert rejected["status"] == "rejected" and rejected["reject_reason"] == "Sekolah belum siap"


def set_foundation_status(client, code, status):
    assert send(client, "PATCH", f"/foundations/{_id(code)}", {"status": status}).status_code == 200


def test_transfer_error_names_what_is_inactive(client, other):
    signin(client, "superadmin")
    schools = {s["code"]: s["id"] for s in client.get("/schools").json()}
    ask = {"school_id": schools["CONTOH"], "to_code": "LAIN"}
    made = send(client, "POST", "/transfers", ask).json()
    signin(other, "yayasan.lain@example.test")  # tujuan setuju lebih dulu, lalu dinonaktifkan
    assert send(other, "POST", f"/transfers/{made['id']}/approve").json()["status"] == "pending"
    set_foundation_status(client, "LAIN", "inactive")
    signin(other, "foundation")
    late = send(other, "POST", f"/transfers/{made['id']}/approve")
    assert late.status_code == 422 and late.json()["detail"] == "inactive_foundation:Yayasan Lain"
    set_foundation_status(client, "LAIN", "active")
    assert send(client, "POST", f"/transfers/{made['id']}/cancel").json()["status"] == "cancelled"
    set_foundation_status(client, "CONTOH", "inactive")
    assert send(client, "POST", "/transfers", ask).json()["detail"] == "inactive_foundation:Yayasan Contoh"
    set_foundation_status(client, "CONTOH", "active")
    assert send(client, "PATCH", f"/schools/{schools['CONTOH']}", {"status": "inactive"}).status_code == 200
    assert send(client, "POST", "/transfers", ask).json()["detail"] == "inactive_school:Sekolah Contoh"


def test_super_admin_assigns_foundation_only_when_none_is_active(client, other):
    signin(client, "superadmin")
    schools = {s["code"]: s["id"] for s in client.get("/schools").json()}
    alone, owned, lain = f"/schools/{schools['LUAR']}", f"/schools/{schools['CONTOH']}", str(_id("LAIN"))
    # Yayasannya masih aktif: harus lewat persetujuan dua pihak.
    assert send(client, "PATCH", owned, {"foundation_id": lain}).json()["detail"] == "needs_transfer"
    # Admin Sekolah tidak bisa menetapkan sendiri.
    signin(other, "admin.lain@example.test")
    assert send(other, "PATCH", alone, {"foundation_id": lain}).status_code == 403 and denied("assign_foundation")
    # Permintaan yang masih menunggu harus diselesaikan dulu.
    made = send(client, "POST", "/transfers", {"school_id": schools["LUAR"], "to_code": "LAIN"}).json()
    assert send(client, "PATCH", alone, {"foundation_id": lain}).json()["detail"] == "transfer_pending"
    send(client, "POST", f"/transfers/{made['id']}/cancel")
    # Belum punya yayasan: langsung.
    assert send(client, "PATCH", alone, {"foundation_id": lain, "city": "Bogor"}).json()["foundation_id"] == lain
    assert send(client, "PATCH", alone, {"foundation_id": lain}).status_code == 200  # tidak berubah
    # Yayasan lama nonaktif: langsung, tetapi hanya ke yayasan yang aktif.
    set_foundation_status(client, "CONTOH", "inactive")
    assert send(client, "PATCH", owned, {"foundation_id": None}).status_code == 422
    assert send(client, "PATCH", owned, {"foundation_id": lain}).json()["foundation_id"] == lain
    assert send(client, "PATCH", owned, {"foundation_id": str(_id("CONTOH"))}).json()["detail"] == "inactive_org"
    signin(other, "yayasan.lain@example.test")
    assert {"CONTOH", "LUAR"} <= {s["code"] for s in other.get("/schools").json()}
    with SessionLocal() as db:
        log = db.scalar(select(AuditLog).where(AuditLog.action == "assign_foundation", AuditLog.result == "ok",
                                               AuditLog.target_id == schools["CONTOH"]))
        assert log.detail == {"before": {"foundation": "CONTOH"}, "after": {"foundation": "LAIN"}}
