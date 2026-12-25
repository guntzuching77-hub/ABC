"""REL-02: memindahkan data dari sistem lama lewat satu file Excel.

    python -m scripts.import_old --template lama.xlsx     buat file kosong berisi judul kolom
    python -m scripts.import_old lama.xlsx                periksa saja, tidak ada yang disimpan
    python -m scripts.import_old lama.xlsx --simpan akun.xlsx

Disimpan hanya bila semua baris benar dan jumlah di database sama dengan jumlah di file; bila tidak, tidak ada yang berubah.
akun.xlsx berisi password sementara: bagikan lewat sekolah, lalu hapus. Password lama tidak bisa dipindahkan.
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import AuditLog, ClassStudent, ClassTeacher, EducationLevel, Foundation, ParentChild, School, SchoolClass, User, UserRole
from app.routers.classes import fitting_level
from app.routers.users import add_user, contact, login_name, taken
from app.schemas import NewClass, NewFoundation, NewSchool

SHEETS = {"yayasan": ["kode", "nama"],
          "sekolah": ["kode", "nama", "kode_yayasan", "jenjang", "npsn", "kota", "provinsi"],
          "kelas": ["kode_sekolah", "nama", "jenjang", "grade"],
          "user": ["id_lama", "nama", "role", "kode_sekolah", "email", "hp", "kelas"],
          "orang_tua": ["id_lama_orang_tua", "id_lama_siswa"]}
ROLES = {"student", "teacher", "parent", "principal", "school_admin"}


def template(path: Path):
    book = Workbook()
    book.remove(book.active)
    for name, columns in SHEETS.items():
        book.create_sheet(name).append(columns)
    book.save(path)


def read(path: Path) -> dict[str, list[dict]]:
    book = load_workbook(path, read_only=True, data_only=True)
    result = {}
    for name, columns in SHEETS.items():
        if name not in book.sheetnames:
            sys.exit(f"Lembar '{name}' tidak ada. Buat contohnya dengan --template.")
        lines = book[name].iter_rows(values_only=True)
        head = [str(c or "").strip().lower() for c in next(lines, ())]
        if missing := set(columns) - set(head):
            sys.exit(f"Lembar '{name}' kurang kolom: {', '.join(sorted(missing))}")
        rows = [{h: str(int(v) if isinstance(v, float) and v.is_integer() else v).strip() if v is not None else "" for h, v in zip(head, line)}
                | {"baris": n} for n, line in enumerate(lines, 2)]
        result[name] = [r for r in rows if any(r.get(c) for c in columns)]
    return result


class Import:
    def __init__(self, db: Session, data: dict):
        self.db, self.data, self.errors, self.accounts = db, data, [], []
        self.foundations = {f.code: f.id for f in db.scalars(select(Foundation))}
        self.schools = {s.code: s.id for s in db.scalars(select(School))}
        self.levels = {x.code: x.id for x in db.scalars(select(EducationLevel))}
        self.rooms = {(r.school_id, r.name): r for r in db.scalars(select(SchoolClass))}
        self.people: dict[str, tuple[User, str]] = {}
        self.added = []

    def each(self, sheet: str, make):
        """Satu baris salah tidak menghentikan pemeriksaan baris lain."""
        for row in self.data[sheet]:
            try:
                with self.db.begin_nested():
                    self.added.append(make(row))
            except ValidationError as e:
                self.errors.append((sheet, row["baris"], "isian salah: " + ", ".join(str(x["loc"][-1]) for x in e.errors() if x["loc"])))
            except (ValueError, KeyError) as e:
                self.errors.append((sheet, row["baris"], str(e.args[0])))
            except HTTPException as e:
                self.errors.append((sheet, row["baris"], str(e.detail)))

    def school(self, code: str):
        if code.upper() not in self.schools:
            raise ValueError(f"kode sekolah tidak dikenal: {code}")
        return self.schools[code.upper()]

    def new(self, row):
        self.db.add(row)
        self.db.flush()
        return row

    def make_foundation(self, r):
        data = NewFoundation(name=r["nama"], code=r["kode"].upper())
        if data.code in self.foundations:
            raise ValueError("kode yayasan sudah ada")
        row = self.new(Foundation(name=data.name.strip(), code=data.code))
        self.foundations[row.code] = row.id
        return row

    def make_school(self, r):
        code, parent = r["kode"].upper(), r["kode_yayasan"].upper()
        if parent and parent not in self.foundations:
            raise ValueError(f"kode yayasan tidak dikenal: {parent}")
        if r["jenjang"] and r["jenjang"].upper() not in self.levels:
            raise ValueError(f"jenjang tidak dikenal: {r['jenjang']}")
        data = NewSchool(name=r["nama"], code=code, foundation_id=self.foundations.get(parent), level=r["jenjang"].upper() or None,
                         npsn=r["npsn"] or None, city=r["kota"] or None, province=r["provinsi"] or None)
        if code in self.schools:
            raise ValueError("kode sekolah sudah ada")
        row = self.new(School(**data.model_dump(exclude={"name", "code"}), name=data.name.strip(), code=code))
        self.schools[code] = row.id
        return row

    def make_class(self, r):
        school = self.school(r["kode_sekolah"])
        if r["jenjang"].upper() not in self.levels:
            raise ValueError(f"jenjang tidak dikenal: {r['jenjang']}")
        data = NewClass(name=r["nama"], level_id=self.levels[r["jenjang"].upper()], grade=r["grade"] or None)
        fitting_level(self.db, data.level_id, data.grade)
        if (school, data.name) in self.rooms:
            raise ValueError("nama kelas sudah ada di sekolah itu")
        row = self.new(SchoolClass(school_id=school, name=data.name, grade=data.grade, level_id=data.level_id))
        self.rooms[school, row.name] = row
        return row

    def make_user(self, r):
        old, role, school = r["id_lama"], r["role"].lower(), self.school(r["kode_sekolah"])
        if not old or old in self.people:
            raise ValueError("id_lama kosong atau dipakai dua kali")
        if role not in ROLES:
            raise ValueError(f"role tidak dikenal: {r['role']}")
        if not 2 <= len(r["nama"]) <= 120:
            raise ValueError("bad_name")
        email, phone = contact(r["email"], r["hp"], role)
        if taken(self.db, email, phone):
            raise ValueError("email atau nomor HP sudah dipakai")
        names = [x.strip() for x in r["kelas"].split(";") if x.strip()]
        rooms = [self.rooms.get((school, n)) for n in names]
        if None in rooms:
            raise ValueError(f"kelas tidak ada di sekolah itu: {names[rooms.index(None)]}")
        if names and role not in ("student", "teacher") or role == "student" and len(names) > 1:
            raise ValueError("siswa paling banyak satu kelas; role lain selain guru tidak punya kelas")
        user, password = add_user(self.db, r["nama"], email, phone, {"role": role, "school_id": school})
        member = ClassStudent if role == "student" else ClassTeacher
        self.db.add_all(member(class_id=room.id, user_id=user.id) for room in rooms)
        self.db.flush()
        self.people[old] = user, role
        self.accounts.append([r["kode_sekolah"].upper(), old, user.name, role, login_name(email, phone), password])
        return user

    def make_parent(self, r):
        pair = [self.people.get(r["id_lama_orang_tua"]), self.people.get(r["id_lama_siswa"])]
        if not pair[0] or not pair[1] or [p[1] for p in pair] != ["parent", "student"]:
            raise ValueError("orang tua atau siswa tidak ada di lembar user")
        if self.db.get(ParentChild, (pair[0][0].id, pair[1][0].id)):
            raise ValueError("hubungan ini sudah ada")
        return self.new(ParentChild(parent_id=pair[0][0].id, student_id=pair[1][0].id))

    def totals(self) -> Counter:
        """Jumlah di database, per role dan sekolah, supaya bisa dibandingkan dengan file."""
        db, total = self.db, Counter()
        for name, model in (("yayasan", Foundation), ("sekolah", School), ("kelas", SchoolClass), ("orang_tua", ParentChild)):
            total[name] = db.scalar(select(func.count()).select_from(model))
        total["anggota kelas"] = sum(db.scalar(select(func.count()).select_from(m)) for m in (ClassStudent, ClassTeacher))
        for code, role, n in db.execute(select(School.code, UserRole.role, func.count()).join(School, School.id == UserRole.school_id)
                                        .group_by(School.code, UserRole.role)):
            total[f"{code} {role}"] = n
        return total

    def expected(self) -> Counter:
        want = Counter({name: len(self.data[name]) for name in ("yayasan", "sekolah", "kelas", "orang_tua")})
        for r in self.data["user"]:
            want[f"{r['kode_sekolah'].upper()} {r['role'].lower()}"] += 1
            want["anggota kelas"] += len([x for x in r["kelas"].split(";") if x.strip()])
        return want

    def run(self) -> bool:
        before = self.totals()
        self.each("yayasan", self.make_foundation)
        self.each("sekolah", self.make_school)
        self.each("kelas", self.make_class)
        self.each("user", self.make_user)
        self.each("orang_tua", self.make_parent)
        after, want, same = self.totals(), self.expected(), True
        print(f"{'':32}{'file':>8}{'masuk':>8}")
        for key in want:
            got = after[key] - before[key]
            same &= got == want[key]
            print(f"{key:32}{want[key]:8}{got:8}{'' if got == want[key] else '  BEDA'}")
        for sheet, line, why in self.errors:
            print(f"  {sheet} baris {line}: {why}")
        return same and not self.errors


def save_accounts(path: Path, rows: list):
    book = Workbook()
    sheet = book.active
    sheet.append(["kode_sekolah", "id_lama", "nama", "role", "masuk_dengan", "password_sementara"])
    for row in rows:
        sheet.append(row)
        for cell in sheet[sheet.max_row]:
            cell.data_type = "s"  # nama yang diawali "=" bukan rumus
    path.touch(mode=0o600)
    book.save(path)


def main(argv=None) -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("file", type=Path)
    ask.add_argument("--template", action="store_true", help="buat file kosong")
    ask.add_argument("--simpan", type=Path, metavar="AKUN.xlsx", help="simpan ke database dan tulis password sementara ke file ini")
    args = ask.parse_args(argv)
    if args.template:
        template(args.file)
        return print(f"{args.file} dibuat.") or 0
    if args.simpan and args.simpan.exists():
        return print(f"{args.simpan} sudah ada. Pakai nama lain.") or 1
    with SessionLocal() as db:
        job = Import(db, read(args.file))
        ok = job.run()
        if not ok or not args.simpan:
            db.rollback()
            print("Semua baris benar. Jalankan lagi dengan --simpan AKUN.xlsx." if ok else "Belum bisa disimpan. Tidak ada yang berubah.")
            return 0 if ok else 1
        db.add(AuditLog(action="import_users", result="ok", detail={"after": {"source": "sistem lama", **{k: len(v) for k, v in job.data.items()}}}))
        save_accounts(args.simpan, job.accounts)
        db.commit()
        print(f"Tersimpan. Password sementara ada di {args.simpan}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
