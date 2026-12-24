"""Akun CONTOH untuk trial (bukan data siswa asli). Jalankan: python -m scripts.seed"""
import os
import secrets
import sys

from sqlalchemy import select

from app import config, security
from app.db import SessionLocal
from app.models import (ClassStudent, ClassTeacher, EducationLevel, Foundation, MfaSecret, ParentChild, School, SchoolClass, User, UserRole)
from app.users import clear_failures

# (kunci, nama, email, hp, [(role, cakupan)]) — cakupan: kode sekolah, atau kode yayasan untuk role foundation
ACCOUNTS = [
    ("superadmin", "Super Admin Contoh", "superadmin@example.test", None, [("super_admin", None)]),
    ("foundation", "Foundation Contoh", "foundation@example.test", None, [("foundation", "CONTOH")]),
    ("admin", "Admin Sekolah Contoh", "admin@example.test", None, [("school_admin", "CONTOH")]),
    ("kepsek", "Kepala Sekolah Contoh", "kepsek@example.test", None, [("principal", "CONTOH")]),
    ("guru", "Guru Contoh", "guru@example.test", "6281200000001", [("teacher", "CONTOH"), ("teacher", "CONTOH2")]),
    ("guru2", "Guru Lain", "guru2@example.test", None, [("teacher", "CONTOH")]),
    ("ortu", "Orang Tua Contoh", None, "6281200000002", [("parent", "CONTOH")]),
    ("siswaA", "Siswa Contoh A", "siswa.a@example.test", None, [("student", "CONTOH")]),
    ("siswaB", "Siswa Contoh B", None, "6281200000011", [("student", "CONTOH")]),
    ("siswaC", "Siswa Contoh C", "siswa.c@example.test", None, [("student", "CONTOH")]),
    ("siswaD", "Siswa Contoh D", "siswa.d@example.test", None, [("student", "CONTOH2")]),
    ("adminLuar", "Admin Sekolah Lain", "admin.lain@example.test", None, [("school_admin", "LUAR")]),
    ("foundationLain", "Yayasan Lain", "yayasan.lain@example.test", None, [("foundation", "LAIN")]),
    ("pembuat", "Pembuat Materi Contoh", "pembuat@example.test", None, [("material_creator", None)]),
]
FOUNDATIONS = [("CONTOH", "Yayasan Contoh"), ("LAIN", "Yayasan Lain")]
SCHOOLS = [("CONTOH", "Sekolah Contoh", "CONTOH"), ("CONTOH2", "Sekolah Contoh Dua", "CONTOH"),
           ("LUAR", "Sekolah Luar (berdiri sendiri)", None)]
LEVELS = [("TK", "Taman Kanak-kanak", None, None), ("SD", "Sekolah Dasar", 1, 6), ("SMP", "Sekolah Menengah Pertama", 7, 9),
          ("SMA", "Sekolah Menengah Atas", 10, 12), ("SMK", "Sekolah Menengah Kejuruan", 10, 12)]
ASSIGNED = [("guru", "siswaA", "CONTOH"), ("guru", "siswaB", "CONTOH"), ("guru", "siswaC", "CONTOH"),
            ("guru", "siswaD", "CONTOH2")]


def get_or_add(db, model, code, **values):
    row = db.scalar(select(model).where(model.code == code))
    if not row:
        row = model(code=code, **values)
        db.add(row)
        db.flush()
    return row


def seed(db, password: str) -> dict:
    """Aman dijalankan berulang: password semua akun contoh di-set ulang."""
    levels = {code: get_or_add(db, EducationLevel, code, name=name, grade_from=low, grade_to=high)
              for code, name, low, high in LEVELS}
    foundations = {code: get_or_add(db, Foundation, code, name=name) for code, name in FOUNDATIONS}
    schools = {code: get_or_add(db, School, code, name=name,
                                foundation_id=foundations[f].id if f else None) for code, name, f in SCHOOLS}
    users = {}
    for key, name, email, phone, roles in ACCOUNTS:
        user = db.scalar(select(User).where(User.email == email if email else User.phone == phone))
        if not user:
            user = User(name=name, email=email, phone=phone, password_hash="")
            db.add(user)
        for role, where in roles:
            scope = {"school_id": None, "foundation_id": None}
            if role == "foundation":
                scope["foundation_id"] = foundations[where].id
            elif where:
                scope["school_id"] = schools[where].id
            if not any(r.role == role and r.school_id == scope["school_id"]
                       and r.foundation_id == scope["foundation_id"] for r in user.roles):
                user.roles.append(UserRole(role=role, **scope))
        user.password_hash = security.hash_password(password)
        user.status = "active"
        user.must_change_password = False
        clear_failures(user)
        db.flush()
        users[key] = user
    for teacher, student, code in ASSIGNED:
        school = schools[code]
        room = db.scalar(select(SchoolClass).join(ClassStudent, ClassStudent.class_id == SchoolClass.id)
                         .where(ClassStudent.user_id == users[student].id, ClassStudent.ended_at.is_(None)))
        if not room:  # siswa hanya di satu kelas
            name = f"{code} 7A"
            room = db.scalar(select(SchoolClass).where(SchoolClass.school_id == school.id, SchoolClass.name == name))
            if not room:
                room = SchoolClass(school_id=school.id, name=name, grade=7, level_id=levels["SMP"].id)
                db.add(room)
                db.flush()
            db.add(ClassStudent(class_id=room.id, user_id=users[student].id))
        if not db.scalar(select(ClassTeacher.id).where(ClassTeacher.class_id == room.id, ClassTeacher.ended_at.is_(None),
                                                       ClassTeacher.user_id == users[teacher].id)):
            db.add(ClassTeacher(class_id=room.id, user_id=users[teacher].id))
        db.flush()
    if not db.get(ParentChild, (users["ortu"].id, users["siswaA"].id)):
        db.add(ParentChild(parent_id=users["ortu"].id, student_id=users["siswaA"].id))
    db.commit()
    return users


if __name__ == "__main__":
    if config.APP_ENV != "local":
        sys.exit("Seed hanya untuk APP_ENV=local")
    password = os.getenv("SEED_PASSWORD") or secrets.token_urlsafe(9)
    with SessionLocal() as db:
        users = seed(db, password)
        if "--reset-mfa" in sys.argv:
            row = db.get(MfaSecret, users["superadmin"].id)
            if row:
                db.delete(row)
                db.commit()
        print(f"\nPassword semua akun contoh: {password}\n")
        for key, name, email, phone, roles in ACCOUNTS:
            role = "+".join(sorted({r for r, _ in roles}))
            print(f"  {role:16} {email or '0' + phone[2:]:28} {name}  (id {users[key].id})")
