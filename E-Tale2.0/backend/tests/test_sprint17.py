"""Sprint 17 (HRD-01, HRD-03, HRD-05): log, arsip 5 tahun, dan uji keamanan ulang."""
import gzip
import json
import re
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app import archive, clock
from app.db import SessionLocal, engine
from app.models import AuditLog, ClassStudent, User, now
from app.models_learning import LogArchive, StudentExit
from app.storage import storage

from .learning_helpers import logged
from .test_rbac import ids, send, signin


def lines(key, tmp_path):
    storage.fetch(key, tmp_path / "arsip.gz")
    with gzip.open(tmp_path / "arsip.gz", "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def test_log_scope(client, users):
    """AC-LOG-01..03."""
    schools, _ = ids()
    with SessionLocal() as db:
        for who, code in (("siswaA", "CONTOH"), ("siswaD", "CONTOH2"), ("adminLuar", "LUAR")):
            db.add(AuditLog(actor_id=users[who].id, action="uji_cakupan", school_id=uuid.UUID(schools[code]), result="ok"))
        db.commit()

    def actors(who, extra=""):
        signin(client, who)
        page = client.get(f"/logs?action=uji_cakupan&size=100{extra}")
        return page.status_code, {i["actor"] for i in page.json().get("items", [])} if page.status_code == 200 else None
    assert actors("admin") == (200, {"Siswa Contoh A"})
    outside, assigned = f"&user_id={users['siswaD'].id}", f"&user_id={users['siswaA'].id}"
    assert actors("admin", outside)[0] == 403 and actors("guru2@example.test", assigned)[0] == 403
    assert logged("read_logs", users["guru2"].id, "denied")[0].target_id == users["siswaA"].id
    assert actors("teacher", assigned) == (200, {"Siswa Contoh A"})
    code, seen = actors("superadmin")
    assert code == 200 and seen and not any("Contoh" in name for name in seen)
    assert actors("student")[0] == 403


def test_log_deletion_only_for_old_rows_during_archive(users):
    with SessionLocal() as db:
        db.add_all([AuditLog(action="uji_lama", result="ok", time=now() - timedelta(days=365 * 6)), AuditLog(action="uji_baru", result="ok")])
        db.commit()
    for setup in ("", "SET LOCAL etale.archive = 'on'; "):
        with pytest.raises(DBAPIError), engine.begin() as c:
            c.execute(text(setup + "DELETE FROM audit_logs WHERE action = 'uji_baru'"))
    with pytest.raises(DBAPIError), engine.begin() as c:
        c.execute(text("DELETE FROM audit_logs WHERE action = 'uji_lama'"))
    with pytest.raises(DBAPIError), engine.begin() as c:
        c.execute(text("SET LOCAL etale.archive = 'on'; UPDATE audit_logs SET action = 'x' WHERE action = 'uji_lama'"))


def test_old_logs_move_to_a_verified_file(users, tmp_path):
    old = now() - timedelta(days=365 * 7)
    with SessionLocal() as db:
        db.add_all([AuditLog(action="uji_arsip", result="ok", time=old, detail={"after": {"n": n}}) for n in range(3)])
        db.commit()
        before = len(list(db.scalars(select(AuditLog.id).where(AuditLog.action == "uji_arsip"))))
        assert archive.archive_logs(db) >= before and archive.archive_logs(db) == 0
        row = db.get(LogArchive, clock.month_start(clock.day(old)))
        assert db.scalar(select(AuditLog.id).where(AuditLog.action == "uji_arsip")) is None
        saved = [x for x in lines(row.file, tmp_path) if x["action"] == "uji_arsip"]
        assert len(saved) == before and row.rows == len(lines(row.file, tmp_path)) and saved[0]["detail"]["after"]


def test_student_archive_after_five_years(users, tmp_path):
    with SessionLocal() as db:
        user = db.get(User, users["siswaA"].id)
        user.status = "inactive"
        db.commit()
        archive.note_exits(db)
        assert archive.archive_students(db) == 0  # baru keluar
        db.get(StudentExit, user.id).left_on = archive.years_ago(clock.today())
        db.commit()
        assert archive.archive_students(db) == 1 and archive.archive_students(db) == 0
        row = db.get(StudentExit, user.id)
        data = lines(row.file, tmp_path)
        assert data[0]["name"] == "Siswa Contoh A" and "password_hash" not in data[0]
        assert {"class_students", "users"} <= {x["table"] for x in data}
        assert db.get(User, user.id)  # data asli tidak dihapus otomatis
        # siswa yang kembali sebelum 5 tahun tidak diarsipkan
        other = db.get(User, users["siswaB"].id)
        other.status = "inactive"
        db.commit()
        archive.note_exits(db)
        assert db.get(StudentExit, other.id)
        other.status = "active"
        db.commit()
        archive.note_exits(db)
        db.expire_all()
        assert db.get(StudentExit, other.id) is None


def test_every_change_needs_the_csrf_token(client):
    """Semua endpoint yang mengubah data menolak permintaan tanpa token CSRF, bahkan dari Super Admin."""
    signin(client, "superadmin")
    checked = 0
    only_reads = {"/assessments/pool"}  # menghitung soal yang tersedia; POST karena isiannya panjang
    for path, methods in client.get("/openapi.json").json()["paths"].items():
        for method in set(methods) - {"get"} if path not in only_reads else ():
            got = client.request(method.upper(), re.sub(r"\{\w+\}", str(uuid.uuid4()), path), json={})
            assert got.status_code == 403 and got.json()["detail"] == "csrf", (method, path, got.text)
            checked += 1
    assert checked > 60


def test_answers_carry_safety_headers(client):
    signin(client, "student")
    headers = client.get("/my/learning").headers
    assert "no-store" in headers["cache-control"]
