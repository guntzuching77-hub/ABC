"""Sprint 11 (LRN-01..06): tugas, My Learning, log aktivitas, pantauan guru, pesan."""
from datetime import timedelta

import pytest

from app import clock
from app.main import app

from .conftest import Client
from .content_helpers import objective, ok
from .learning_helpers import logged, material, notes
from .test_rbac import send, signin


@pytest.fixture
def third(users):
    with Client(app) as c:
        yield c


@pytest.fixture
def lesson(client):
    signin(client, "superadmin")
    return material(client, objective(client))


def room(teacher):
    return next(c["id"] for c in teacher.get("/classes").json())


def test_only_assigned_material_can_be_opened(client, other, third, lesson, users):
    signin(third, "student")
    assert third.get("/my/learning").json()["items"] == []
    assert third.get(f"/materials/{lesson}").status_code == 403
    assert third.get(f"/materials/{lesson}/questions").status_code in (403, 404)
    signin(other, "teacher")
    task = ok(send(other, "POST", "/tasks", {"material_id": lesson, "student_ids": [str(users["siswaA"].id)], "note": "Baca dulu"}), 201)
    assert task["students"] == 1 and task["done"] == 0
    item = third.get("/my/learning").json()["items"][0]
    assert item["material_id"] == lesson and item["note"] == "Baca dulu" and item["days_left"] == 14 and item["usable"]
    assert send(third, "POST", f"/materials/{lesson}/complete").json()["detail"] == "open_first"
    page = ok(third.get(f"/materials/{lesson}"))
    assert page["study"] == {"open": True} and page["in_library"] is False
    ok(send(third, "POST", f"/materials/{lesson}/complete"))
    done = third.get("/my/learning").json()["items"][0]
    assert done["status"] == "done" and not done["late"]
    ok(send(third, "POST", f"/materials/{lesson}/complete"))  # ketukan kedua aman
    signin(client, "siswa.c@example.test")  # teman sekelas yang tidak diberi tugas
    assert client.get(f"/materials/{lesson}").status_code == 403
    assert send(client, "POST", f"/materials/{lesson}/complete").status_code == 403
    detail = ok(other.get(f"/tasks/{task['id']}"))
    assert detail["done"] == 1 and detail["items"][0]["student"] == "Siswa Contoh A"
    assert [n.kind for n in notes(users["siswaA"].id)] == ["task"]


def test_class_task_reaches_new_member_and_can_be_cancelled(client, other, third, lesson, users):
    signin(other, "teacher")
    task = ok(send(other, "POST", "/tasks", {"material_id": lesson, "class_id": room(other)}), 201)
    assert task["students"] == 3 and task["class"]
    from sqlalchemy import update
    from app.db import SessionLocal
    from app.models import ClassStudent, now
    with SessionLocal() as db:  # siswa baru di kelas yang sama
        from app.models import SchoolClass, User, UserRole
        import uuid
        row = db.get(SchoolClass, uuid.UUID(room(other)))
        new = User(name="Siswa Baru", email="baru@example.test", password_hash=users["siswaA"].password_hash)
        new.roles = [UserRole(role="student", school_id=row.school_id)]
        db.add(new)
        db.flush()
        db.add(ClassStudent(class_id=row.id, user_id=new.id))
        db.commit()
    signin(third, "baru@example.test")
    assert len(third.get("/my/learning").json()["items"]) == 1
    assert len(third.get("/my/learning").json()["items"]) == 1
    ok(send(other, "POST", f"/tasks/{task['id']}/cancel"))
    assert third.get("/my/learning").json()["items"] == []
    assert third.get(f"/materials/{lesson}").status_code == 403
    assert send(other, "POST", f"/tasks/{task['id']}/cancel").json()["detail"] == "wrong_status"


def test_task_rules(client, other, third, lesson, users):
    signin(other, "teacher")
    base = {"material_id": lesson, "student_ids": [str(users["siswaA"].id)]}
    assert send(other, "POST", "/tasks", {**base, "due_on": str(clock.today() - timedelta(days=1))}).json()["detail"] == "bad_due_date"
    assert send(other, "POST", "/tasks", {**base, "class_id": room(other)}).status_code == 422
    assert send(other, "POST", "/tasks", {"material_id": lesson}).status_code == 422
    assert send(other, "POST", "/tasks", {**base, "kind": "recommendation"}).status_code == 422  # alasan wajib
    assert send(other, "POST", "/tasks", {**base, "student_ids": [str(users["siswaD"].id)]}).status_code == 403  # sekolah lain
    task = ok(send(other, "POST", "/tasks", base), 201)
    signin(third, "guru2@example.test")
    assert send(third, "POST", "/tasks", base).status_code == 403  # bukan siswanya
    assert third.get(f"/tasks/{task['id']}").status_code == 403
    assert send(third, "POST", f"/tasks/{task['id']}/cancel").status_code == 403
    assert third.get("/tasks").json() == []
    for who, status in (("principal", 200), ("admin", 200), ("admin.lain@example.test", 403), ("student", 403), ("parent", 403)):
        signin(third, who)
        assert third.get(f"/tasks/{task['id']}").status_code == status, who
        assert send(third, "POST", "/tasks", base).status_code == 403, who
    signin(client, "superadmin")
    ok(send(client, "POST", f"/materials/{lesson}/flags", {"is_standard": False}))
    assert send(other, "POST", "/tasks", base).status_code == 403  # tanpa lisensi


def test_activity_is_logged_without_answers(client, other, third, lesson, users):
    signin(other, "teacher")
    ok(send(other, "POST", "/tasks", {"material_id": lesson, "student_ids": [str(users["siswaA"].id)]}), 201)
    signin(third, "student")
    ok(third.get(f"/materials/{lesson}"))
    ok(send(third, "POST", f"/materials/{lesson}/complete"))
    rows = logged("open_material", users["siswaA"].id) + logged("complete_material", users["siswaA"].id)
    assert [r.action for r in rows] == ["open_material", "complete_material"]
    assert "Isi materi" not in str([r.detail for r in rows])


def test_messages_reach_assigned_students_only(client, other, third, users):
    signin(other, "teacher")
    body = "Jangan lupa membaca halaman tiga."
    assert send(other, "POST", "/messages", {"student_ids": [str(users["siswaD"].id)], "body": body}).status_code == 403
    assert ok(send(other, "POST", "/messages", {"class_id": room(other), "body": body}), 201) == {"students": 3}
    signin(third, "student")
    mail = third.get("/messages").json()
    assert mail[0]["body"] == body and mail[0]["from"] == "Guru Contoh" and mail[0]["read_at"] is None
    ok(send(third, "POST", f"/messages/{mail[0]['id']}/read"))
    assert other.get("/messages").json()[0]["read"] == 1
    assert send(third, "POST", "/messages", {"student_ids": [str(users["siswaB"].id)], "body": "hai"}).status_code == 403
    signin(client, "siswa.c@example.test")
    assert send(client, "POST", f"/messages/{mail[0]['id']}/read").status_code == 403  # pesan orang lain
    signin(client, "parent")
    assert client.get("/messages").status_code == 403
    assert body not in str([r.detail for r in logged("send_message", users["guru"].id)])
    assert body not in str([n.data for n in notes(users["siswaA"].id)])


def test_teacher_dashboard_scope(client, other, third, lesson, users):
    signin(other, "teacher")
    ok(send(other, "POST", "/tasks", {"material_id": lesson, "class_id": room(other)}), 201)
    page = ok(other.get("/teaching"))
    assert {s["name"] for s in page["students"]} == {"Siswa Contoh A", "Siswa Contoh B", "Siswa Contoh C"}
    assert all(s["open"] == 1 and s["scores"]["reading"] is None for s in page["students"]) and page["inactive"] == 3
    assert ok(other.get(f"/teaching?class_id={room(other)}"))["classes"][0]["students"] == 3
    signin(third, "guru2@example.test")
    assert third.get("/teaching").json()["students"] == []
    assert third.get(f"/teaching?class_id={room(other)}").status_code == 403
    signin(third, "principal")
    assert len(ok(third.get("/teaching"))["students"]) == 3
    for who in ("student", "parent", "superadmin", "creator", "foundation"):
        signin(third, who)
        assert third.get("/teaching").status_code == 403, who
