"""REL-02 dan REL-03: 14 kriteria MVP (PRD 9.3) dijalankan berurutan lewat API, dan impor data lama."""
import uuid

import pytest
from openpyxl import load_workbook
from sqlalchemy import func, select

from app import clock
from app.db import SessionLocal
from app.main import app
from app.models import ClassStudent, EducationLevel, School, User
from scripts import import_old

from .conftest import Client
from .content_helpers import objective, ok, published
from .learning_helpers import bank, run
from .test_rbac import send, signin
from .test_sprint6 import backdate, invoices, plan, subscribe
from .test_sprint7 import product

NEW = "Password-baru-2026"


def person(boss, name, role, email, **scope):
    """Akun baru lewat layar pengelola, lalu masuk dan mengganti password sementaranya."""
    row = ok(send(boss, "POST", "/users", {"name": name, "role": role, "email": email, **scope}), 201)
    who = Client(app)
    assert who.login(email, row["temporary_password"]).status_code == 200
    ok(send(who, "POST", "/auth/password", {"current_password": row["temporary_password"], "new_password": NEW}))
    if not who.get("/auth/me").is_success:
        assert who.login(email, NEW).status_code == 200
    who.id = row["id"]
    return who


def test_fourteen_criteria(client):
    signin(client, "superadmin")
    tag = objective(client, "grammar", "Simple Present")
    bank(tag, 40)
    start = clock.add_months(clock.month_start(clock.today()), -1)
    # 1 dan 2: yayasan dan sekolah SD, SMP, SMA, SMK
    foundation = ok(send(client, "POST", "/foundations", {"name": "Yayasan UAT", "code": "UAT"}), 201)["id"]
    schools = {k: ok(send(client, "POST", "/schools", {"name": f"{k} UAT", "code": f"UAT{k}", "level": k, "foundation_id": foundation}), 201)["id"]
               for k in ("SD", "SMP", "SMA", "SMK")}
    owner = person(client, "Pengurus UAT", "foundation", "uat.yayasan@example.test", foundation_id=foundation)
    assert {s["name"] for s in owner.get("/schools").json()} == {f"{k} UAT" for k in schools}
    # 3: tiap sekolah punya admin sendiri dan hanya melihat sekolahnya
    admins = {k: person(client, f"Admin {k}", "school_admin", f"uat.admin.{k.lower()}@example.test", school_id=i) for k, i in schools.items()}
    assert all([s["id"] for s in a.get("/schools").json()] == [schools[k]] for k, a in admins.items())
    # 4: admin membuat guru dan siswa, lalu kelasnya
    admin, smp = admins["SMP"], schools["SMP"]
    teacher = person(admin, "Guru UAT", "teacher", "uat.guru@example.test", school_id=smp)
    student = person(admin, "Siswa UAT", "student", "uat.siswa@example.test", school_id=smp)
    principal = person(client, "Kepsek UAT", "principal", "uat.kepsek@example.test", school_id=smp)
    with SessionLocal() as db:
        level = str(db.scalar(select(EducationLevel.id).where(EducationLevel.code == "SMP")))
    room = ok(send(admin, "POST", "/classes", {"name": "7 UAT", "level_id": level, "grade": 7}), 201)["id"]
    for member, kind in ((teacher, "teacher"), (student, "student")):
        ok(send(admin, "POST", f"/classes/{room}/members", {"user_id": member.id, "kind": kind}))
    # 5: user dihitung untuk langganan
    sub = subscribe(client, plan(client), foundation_id=foundation, start=start.isoformat())
    assert sub["usage"]["total"] == 8  # 1 pengurus, 4 admin, guru, siswa, kepala sekolah
    # 6: materi Grammar
    book = published(client, tag, "Grammar UAT")
    # 7: sekolah membeli, kepala sekolah menyetujui
    goods = product(client, [book], "monthly", 250_000)
    license_id = ok(send(admin, "POST", "/licenses", {"product_id": goods}), 201)["id"]
    ok(send(principal, "POST", f"/licenses/{license_id}/approve"))
    # 8: guru memberi materi
    task = ok(send(teacher, "POST", "/tasks", {"material_id": book, "class_id": room}), 201)
    assert task["students"] == 1
    # 9: siswa membuka materi dan mengerjakan assessment
    assert run(student, "placement", "grammar")["status"] == "submitted"
    ok(student.get(f"/materials/{book}"))
    ok(send(student, "POST", f"/materials/{book}/complete"))
    # 10: learning map diperbarui
    node = next(i for g in student.get("/my/learning-map").json()["skills"] if g["skill"] == "grammar" for i in g["items"] if i["name"] == "Simple Present")
    assert node["level"] and node["evidence"]["items"] and node["completion"] == "completed"
    # 11: guru melihat perkembangan
    row = teacher.get("/teaching").json()["students"][0]
    assert (row["name"], row["done"]) == ("Siswa UAT", 1) and row["scores"]["grammar"] is not None
    assert teacher.get(f"/users/{student.id}/learning-map").status_code == 200
    # 12: kepala sekolah melihat laporan
    report = principal.get("/reports/school").json()
    assert report["summary"]["students"] == 1 and report["summary"]["assessments"] == 1
    # 13: yayasan melihat laporan semua sekolah
    assert {s["name"] for s in owner.get("/reports/foundation").json()["schools"]} == {f"{k} UAT" for k in schools}
    # 14: Super Admin melihat penggunaan dan pendapatan
    backdate(start)
    ok(send(client, "POST", "/billing/run", {"month": start.isoformat()[:7]}))
    bill = invoices(client)[0]
    paid = ok(send(client, "POST", f"/invoices/{bill['id']}/payments", {"amount": bill["total"], "paid_on": clock.today().isoformat()}), 201)
    ok(send(client, "POST", f"/payments/{paid['payment_id']}/verify"))
    seen = client.get("/reports/platform").json()
    assert seen["income"] == bill["total"] and seen["active"]["student"] >= 1
    # isolasi: admin sekolah lain tidak bisa membuka siswa ini
    assert admins["SMA"].get(f"/users/{student.id}/learning-map").status_code == 403


@pytest.fixture
def old(tmp_path, users):
    path = tmp_path / "lama.xlsx"
    assert import_old.main([str(path), "--template"]) == 0
    book = load_workbook(path)
    for sheet, rows in {
        "yayasan": [["LAMA", "Yayasan Lama"]],
        "sekolah": [["LAMA1", "SMP Lama", "LAMA", "SMP", None, "Bandung", None]],
        "kelas": [["LAMA1", "7A", "SMP", 7]],
        "user": [[1, "Guru Lama", "teacher", "LAMA1", "guru.lama@example.test", None, "7A"], [2, "Siswa Lama", "student", "LAMA1", None, "081299900001", "7A"],
                 [3, "Ibu Lama", "parent", "LAMA1", None, "081299900002", None]],
        "orang_tua": [[3, 2]]}.items():
        for row in rows:
            book[sheet].append(row)
    book.save(path)
    return path


def test_old_data_is_checked_then_saved_with_equal_counts(old, tmp_path, capsys, client):
    out = tmp_path / "akun.xlsx"
    assert import_old.main([str(old)]) == 0  # hanya diperiksa
    with SessionLocal() as db:
        assert not db.scalar(select(School.id).where(School.code == "LAMA1"))
    assert import_old.main([str(old), "--simpan", str(out)]) == 0
    assert "BEDA" not in capsys.readouterr().out
    rows = {r[1]: r for r in load_workbook(out).active.iter_rows(min_row=2, values_only=True)}
    assert client.login(rows["2"][4], rows["2"][5]).status_code == 200 and client.get("/auth/me").json()["must_change_password"]
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(ClassStudent).join(User, User.id == ClassStudent.user_id).where(User.name == "Siswa Lama")) == 1
    assert import_old.main([str(old), "--simpan", str(tmp_path / "lagi.xlsx")]) == 1  # tidak bisa masuk dua kali


def test_one_bad_row_saves_nothing(old, tmp_path, capsys, users):
    book = load_workbook(old)
    book["user"].append([4, "Guru Dua", "teacher", "TIDAKADA", "dua@example.test", None, None])
    book["user"].append([5, "Guru Tiga", "teacher", "LAMA1", "guru@example.test", None, None])
    book.save(old)
    out = tmp_path / "akun.xlsx"
    assert import_old.main([str(old), "--simpan", str(out)]) == 1 and not out.exists()
    text = capsys.readouterr().out
    assert "user baris 5: kode sekolah tidak dikenal" in text and "user baris 6: email atau nomor HP sudah dipakai" in text and "BEDA" in text
    with SessionLocal() as db:
        assert not db.scalar(select(School.id).where(School.code == "LAMA1"))


def test_certificates_only_for_known_school_addresses(client, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "BASE_DOMAIN", "etale.test")
    with SessionLocal() as db:
        db.scalar(select(School).where(School.code == "CONTOH")).subdomain = "contoh"
        db.commit()
    found = {d: client.get("/tls/allowed", params={"domain": d}).status_code for d in ("etale.test", "contoh.etale.test", "asing.etale.test", "contoh.lain.id", str(uuid.uuid4()))}
    assert list(found.values()) == [200, 200, 404, 404, 404]


def test_many_wrong_passwords_from_one_address_are_refused(client, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "IP_MAX_FAILED", 0)
    answer = client.login("guru@example.test")
    assert (answer.status_code, answer.json()["detail"]) == (429, "too_many_attempts")
