"""USR-05: kelas, jenjang (grade), dan penugasan guru. Riwayat tidak dihapus."""
import uuid

from fastapi import APIRouter, Depends, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..excel import MAX_IMPORT_BYTES, open_book, table as sheet_table, workbook
from ..models import ClassStudent, ClassTeacher, EducationLevel, SchoolClass, User, UserRole, now, touch
from ..rbac import Ctx, context, deny, scope
from ..schemas import ClassUpdate, Member, NewClass, Promotion
from ..stamps import stamps
from ..usage import used_classes

router = APIRouter(prefix="/classes", tags=["classes"])
TABLES = {"student": ClassStudent, "teacher": ClassTeacher}


def allowed(db: Session, request: Request, ctx: Ctx, letter: str, action: str):
    """Selalu di sekolah aktif."""
    schools = scope(db, ctx, "assignment", letter)
    if schools is None or ctx.school_id not in schools:
        deny(db, request, ctx, action)


def one_class(db: Session, request: Request, ctx: Ctx, class_id: uuid.UUID, action: str) -> SchoolClass:
    row = db.get(SchoolClass, class_id)
    if not row or row.school_id != ctx.school_id:
        deny(db, request, ctx, action, target=class_id)
    return row


def class_json(db: Session, ctx: Ctx, c: SchoolClass):
    def members(table):
        query = (select(User.id, User.name).join(table, table.user_id == User.id)
                 .where(table.class_id == c.id, table.ended_at.is_(None), User.status == "active").order_by(User.name))
        return [{"id": str(i), "name": n} for i, n in db.execute(query)]

    return {"id": str(c.id), "code": c.code, "name": c.name, "grade": c.grade,
            "level_id": str(c.level_id), "level": c.level.code, **stamps(db, ctx, c),
            "in_use": bool(used_classes(db, [c.id])),
            "students": members(ClassStudent), "teachers": members(ClassTeacher)}


def fitting_level(db: Session, level_id: uuid.UUID, grade: int | None, keep: uuid.UUID | None = None) -> EducationLevel:
    """Jenjang aktif (atau yang memang sudah dipakai kelas ini) dengan grade yang cocok."""
    level = db.get(EducationLevel, level_id)
    if not level or (level.status != "active" and level.id != keep):
        fail(422, "bad_level")
    if not level.fits(grade):
        fail(422, "bad_grade")
    return level


def visible_classes(ctx: Ctx):
    query = select(SchoolClass).where(SchoolClass.school_id == ctx.school_id).order_by(SchoolClass.grade, SchoolClass.name)
    if not (ctx.has("school_admin") or ctx.has("principal")):  # guru: hanya kelasnya
        query = query.where(SchoolClass.id.in_(select(ClassTeacher.class_id).where(
            ClassTeacher.user_id == ctx.user.id, ClassTeacher.ended_at.is_(None))))
    return query


@router.get("")
def list_classes(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    allowed(db, request, ctx, "R", "list_classes")
    query = visible_classes(ctx)
    return [class_json(db, ctx, c) for c in db.scalars(query)]


@router.post("", status_code=201, dependencies=[Depends(require_csrf)])
def create_class(data: NewClass, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    allowed(db, request, ctx, "C", "create_class")
    name = data.name.strip()
    if db.scalar(select(SchoolClass.id).where(SchoolClass.school_id == ctx.school_id, SchoolClass.name == name)):
        fail(409, "name_taken")
    level = fitting_level(db, data.level_id, data.grade)
    row = SchoolClass(school_id=ctx.school_id, name=name, grade=data.grade, level_id=level.id)
    db.add(row)
    db.flush()
    audit(db, request, "create_class", actor=ctx.user.id, target=row.id, school=ctx.school_id,
          detail={"after": {"name": name, "level": level.code, "grade": data.grade}})
    db.commit()
    return class_json(db, ctx, row)


@router.patch("/{class_id}", dependencies=[Depends(require_csrf)])
def update_class(class_id: uuid.UUID, data: ClassUpdate, request: Request, ctx: Ctx = Depends(context),
                 db: Session = Depends(get_db)):
    allowed(db, request, ctx, "U", "update_class")
    row = one_class(db, request, ctx, class_id, "update_class")
    name = data.name.strip()
    if db.scalar(select(SchoolClass.id).where(SchoolClass.school_id == ctx.school_id, SchoolClass.name == name,
                                              SchoolClass.id != row.id)):
        fail(409, "name_taken")
    level = fitting_level(db, data.level_id, data.grade, keep=row.level_id)
    before = {"name": row.name, "level": row.level.code, "grade": row.grade}
    after = {"name": name, "level": level.code, "grade": data.grade}
    row.name, row.grade, row.level = name, data.grade, level
    if before != after:
        audit(db, request, "update_class", actor=ctx.user.id, target=row.id, school=ctx.school_id,
              detail={"before": before, "after": after})
    db.commit()
    return class_json(db, ctx, row)


@router.delete("/{class_id}", status_code=204, dependencies=[Depends(require_csrf)])
def delete_class(class_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    allowed(db, request, ctx, "C", "delete_class")
    row = one_class(db, request, ctx, class_id, "delete_class")
    if used_classes(db, [row.id]):
        fail(409, "in_use")
    audit(db, request, "delete_class", actor=ctx.user.id, target=row.id, school=ctx.school_id,
          detail={"before": {"name": row.name, "grade": row.grade}})
    db.delete(row)
    db.commit()


def enroll(db: Session, request: Request, ctx: Ctx, row: SchoolClass, user: User, kind: str) -> bool:
    """False bila sudah menjadi anggota kelas ini."""
    table = TABLES[kind]
    current = list(db.scalars(select(table).where(table.user_id == user.id, table.ended_at.is_(None))))
    if any(m.class_id == row.id for m in current):
        return False
    if kind == "student":  # siswa hanya di satu kelas; pindah kelas menutup yang lama
        for old in current:
            old.ended_at = now()
    db.add(table(class_id=row.id, user_id=user.id))
    touch(row, ctx.user.id)
    audit(db, request, "assign", actor=ctx.user.id, target=user.id, school=ctx.school_id,
          detail={"after": {"class_id": str(row.id), "as": kind}})
    return True


@router.post("/{class_id}/members", dependencies=[Depends(require_csrf)])
def add_member(class_id: uuid.UUID, data: Member, request: Request, ctx: Ctx = Depends(context),
               db: Session = Depends(get_db)):
    allowed(db, request, ctx, "U", "assign")
    row = one_class(db, request, ctx, class_id, "assign")
    user = db.get(User, data.user_id, with_for_update=True)
    if (not user or user.status != "active"
            or not any(r.role == data.kind and r.school_id == ctx.school_id for r in user.roles)):
        deny(db, request, ctx, "assign", target=data.user_id)
    enroll(db, request, ctx, row, user, data.kind)
    db.commit()
    return class_json(db, ctx, row)


@router.post("/{class_id}/members/end", dependencies=[Depends(require_csrf)])
def end_member(class_id: uuid.UUID, data: Member, request: Request, ctx: Ctx = Depends(context),
               db: Session = Depends(get_db)):
    allowed(db, request, ctx, "U", "unassign")
    row = one_class(db, request, ctx, class_id, "unassign")
    table = TABLES[data.kind]
    for member in db.scalars(select(table).where(table.class_id == row.id, table.user_id == data.user_id,
                                                 table.ended_at.is_(None))):
        member.ended_at = now()
        touch(row, ctx.user.id)
        audit(db, request, "unassign", actor=ctx.user.id, target=data.user_id, school=ctx.school_id,
              detail={"before": {"class_id": str(row.id), "as": data.kind}})
    db.commit()
    return class_json(db, ctx, row)


# --- ORG-02: kenaikan kelas massal ---
@router.post("/promote", dependencies=[Depends(require_csrf)])
def promote(data: Promotion, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Semua perpindahan dihitung dari keadaan sebelum tombol ditekan, lalu disimpan sekaligus atau tidak sama sekali.

    Jadi 7A ke 8A dan 8A ke 9A bisa diproses bersamaan tanpa siswanya tercampur.
    """
    allowed(db, request, ctx, "U", "promote")
    ids = {i for m in data.moves for i in (m.from_id, m.to_id) if i}
    rooms = {c.id: c for c in db.scalars(select(SchoolClass).where(SchoolClass.id.in_(ids),
                                                                  SchoolClass.school_id == ctx.school_id))}
    if set(rooms) != ids:
        deny(db, request, ctx, "promote")
    students = [i for m in data.moves for i in m.student_ids]
    if len(students) != len(set(students)) or any(m.from_id == m.to_id for m in data.moves):
        fail(422, "invalid_input")
    # Urutan kunci tetap supaya dua proses bersamaan tidak saling menunggu.
    list(db.scalars(select(User.id).where(User.id.in_(students)).order_by(User.id).with_for_update()))
    current = {(m.class_id, m.user_id): m for m in db.scalars(select(ClassStudent).where(
        ClassStudent.user_id.in_(students), ClassStudent.ended_at.is_(None)))}
    moment, moved, left = now(), 0, 0
    for move in data.moves:
        for student in move.student_ids:
            old = current.get((move.from_id, student))
            if not old:  # daftar di layar sudah tidak sesuai keadaan sekarang
                db.rollback()
                fail(409, "class_changed")
            old.ended_at = moment
            if move.to_id:
                db.add(ClassStudent(class_id=move.to_id, user_id=student, started_at=moment))
                moved += 1
            else:
                left += 1
            audit(db, request, "promote", actor=ctx.user.id, target=student, school=ctx.school_id,
                  detail={"before": {"class": rooms[move.from_id].name},
                          "after": {"class": rooms[move.to_id].name if move.to_id else "-"}})
    for row in rooms.values():
        touch(row, ctx.user.id)
    db.commit()
    return {"moved": moved, "left": left}


# --- ORG-03: export dan import Excel ---
@router.get("/export")
def export_classes(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Hanya kelas yang boleh dilihat. Berkasnya bisa diubah lalu diimpor lagi."""
    allowed(db, request, ctx, "R", "export_classes")
    rooms = list(db.scalars(visible_classes(ctx)))
    members = []
    for role, table in (("teacher", ClassTeacher), ("student", ClassStudent)):
        for room, code, name in db.execute(
                select(table.class_id, User.code, User.name).join(User, User.id == table.user_id)
                .where(table.class_id.in_([c.id for c in rooms]), table.ended_at.is_(None), User.status == "active")
                .order_by(User.name)):
            members.append((room, role, code, name))
    order = {c.id: (n, c.name) for n, c in enumerate(rooms)}
    members.sort(key=lambda m: order[m[0]][0])
    audit(db, request, "export_classes", actor=ctx.user.id, school=ctx.school_id,
          detail={"after": {"classes": len(rooms), "members": len(members)}})
    db.commit()
    return workbook([
        ("Kelas", ["kode", "nama", "jenjang", "grade"], [[c.code, c.name, c.level.code, c.grade] for c in rooms]),
        ("Anggota", ["kelas", "peran", "kode_user", "nama_user"],
         [[order[room][1], role, code, name] for room, role, code, name in members]),
    ], "kelas.xlsx")


@router.post("/import", dependencies=[Depends(require_csrf)])
def import_classes(file: UploadFile, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Lembar pertama: nama, jenjang, grade, dan kode (diisi hanya untuk mengubah kelas yang ada).
    Lembar "Anggota" boleh tidak ada: kelas, peran (student/teacher), kode_user. Import hanya menambah anggota.
    Baris benar disimpan; baris salah dilaporkan tanpa memantulkan isinya."""
    allowed(db, request, ctx, "C", "import_classes")
    book = open_book(file.file.read(MAX_IMPORT_BYTES + 1))
    rows = sheet_table(book.worksheets[0], {"nama", "jenjang", "grade"})
    people = next((sheet_table(s, {"kelas", "peran", "kode_user"}, 5000) for s in book.worksheets[1:]
                   if s.title.strip().lower() == "anggota"), [])
    levels = {l.code.upper(): l for l in db.scalars(select(EducationLevel).where(EducationLevel.status == "active"))}
    rooms = list(db.scalars(select(SchoolClass).where(SchoolClass.school_id == ctx.school_id)))
    by_code, by_name = {c.code: c for c in rooms}, {c.name: c for c in rooms}
    created = updated = assigned = 0
    errors = []

    def wrong(sheet: str, row: dict, error: str):
        errors.append({"sheet": sheet, "row": row["row"], "error": error})

    for row in rows:
        name, level = row["nama"], levels.get(row["jenjang"].upper())
        grade = int(row["grade"]) if row["grade"].isdecimal() and len(row["grade"]) <= 2 else None
        found = by_code.get(row.get("kode", "").upper()) if row.get("kode") else None
        if row.get("kode") and not found:
            wrong("Kelas", row, "class_not_found")
        elif not 1 <= len(name) <= 60:
            wrong("Kelas", row, "bad_class_name")
        elif by_name.get(name) not in (None, found):
            wrong("Kelas", row, "name_taken")
        elif not level and not (found and found.level.code == row["jenjang"].upper()):
            wrong("Kelas", row, "bad_level")
        elif (row["grade"] and grade is None) or not (level or found.level).fits(grade):
            wrong("Kelas", row, "bad_grade")
        else:
            level = level or found.level
            after = {"name": name, "level": level.code, "grade": grade}
            if found:
                before = {"name": found.name, "level": found.level.code, "grade": found.grade}
                if before == after:
                    continue
                del by_name[found.name]
                found.name, found.level, found.grade = name, level, grade
                updated += 1
                audit(db, request, "update_class", actor=ctx.user.id, target=found.id, school=ctx.school_id,
                      detail={"before": before, "after": after})
            else:
                found = SchoolClass(school_id=ctx.school_id, name=name, level=level, grade=grade)
                db.add(found)
                created += 1
            db.flush()
            if not any(c is found for c in rooms):
                rooms.append(found)
                audit(db, request, "create_class", actor=ctx.user.id, target=found.id, school=ctx.school_id,
                      detail={"after": {**after, "source": "import"}})
            by_name[name] = found
    seen: dict[uuid.UUID, uuid.UUID] = {}
    for row in people:
        kind, room = row["peran"].lower(), by_name.get(row["kelas"])
        if not room:
            wrong("Anggota", row, "class_not_found")
            continue
        user = db.scalar(select(User).where(User.code == row["kode_user"].upper()).with_for_update())
        if kind not in TABLES or not user or user.status != "active" or not any(
                r.role == kind and r.school_id == ctx.school_id for r in user.roles):
            wrong("Anggota", row, "user_not_found")  # sama untuk 'tidak ada' dan 'di sekolah lain'
            continue
        if kind == "student" and seen.setdefault(user.id, room.id) != room.id:
            wrong("Anggota", row, "two_classes")
            continue
        if enroll(db, request, ctx, room, user, kind):
            assigned += 1
            db.flush()
    audit(db, request, "import_classes", actor=ctx.user.id, school=ctx.school_id,
          detail={"after": {"created": created, "updated": updated, "assigned": assigned, "errors": len(errors)}})
    db.commit()
    return {"created": created, "updated": updated, "assigned": assigned, "errors": errors}
