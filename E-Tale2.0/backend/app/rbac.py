"""RBAC-01..03: matriks hak akses PRD 5.9, cakupan sekolah/yayasan, dan penolakan yang tercatat.

Aturan dasar: yang tidak tertulis di MATRIX berarti DITOLAK.
"""
import uuid
from dataclasses import dataclass, field

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import billing
from .db import get_db
from .deps import audit, current_session, fail
from .models import (SCHOOL_ROLES, ClassStudent, ClassTeacher, Foundation, LoginSession, School, SchoolClass, User,
                     UserRole)

SA, FA, PR, AD, TE, ST, PA, PM = ("super_admin", "foundation", "principal", "school_admin", "teacher",
                                  "student", "parent", "material_creator")
ORDER = (SA, FA, PR, AD, TE, ST, PA, PM)


def _row(*cells: str) -> dict[str, str]:
    return {role: cell for role, cell in zip(ORDER, cells, strict=True) if cell != "-"}


# C=buat R=lihat U=ubah D=hapus A=setujui. Cakupan (tanda * di PRD) ditegakkan oleh scope().
MATRIX = {
    #                       SA      FA     PR     AD      TE     ST    PA    PM
    "platform":       _row("CRUD", "-",   "-",   "-",    "-",   "-",  "-",  "-"),
    "foundations":    _row("CRUD", "RU",  "-",   "-",    "-",   "-",  "-",  "-"),
    "schools":        _row("CRU",  "RU",  "R",   "RU",   "-",   "-",  "-",  "-"),
    "users":          _row("CRU",  "CRU", "RU",  "CRU",  "R",   "R",  "-",  "-"),
    "reset_otp":      _row("-",    "-",   "-",   "-",    "C",   "-",  "-",  "-"),
    "assignment":     _row("-",    "-",   "R",   "CRU",  "R",   "-",  "-",  "-"),
    "subscription":   _row("CRUD", "R",   "R",   "R",    "-",   "-",  "-",  "-"),
    "materials":      _row("CRUD", "-",   "A",   "C",    "C",   "-",  "-",  "CRU"),
    "purchase":       _row("-",    "A",   "A",   "CRUD", "-",   "-",  "-",  "-"),
    "learning_task":  _row("-",    "-",   "R",   "R",    "CRUD", "-", "-",  "-"),
    "assessment":     _row("-",    "-",   "R",   "R",    "CRU", "R",  "R",  "-"),
    "learning_map":   _row("-",    "R",   "R",   "R",    "RU",  "R",  "R",  "-"),
    "progress":       _row("-",    "R",   "R",   "R",    "R",   "R",  "R",  "-"),
    "school_reports": _row("R",    "R",   "R",   "R",    "R",   "R",  "-",  "-"),
    "activity_log":   _row("R",    "R",   "R",   "R",    "R",   "-",  "-",  "R"),
    "approval":       _row("A",    "-",   "-",   "-",    "-",   "-",  "-",  "R"),
    "commission":     _row("CRUD", "R",   "R",   "R",    "-",   "-",  "-",  "R"),
    # Di luar PRD 5.9: C=bertanya, U=menjawab dan mengelola. Pertanyaan orang lain hanya terlihat oleh Super Admin (routers/qna.py).
    "qna":            _row("RUD",  "CR",  "CR",  "CR",   "CR",  "CR", "CR", "CR"),
}


@dataclass
class Ctx:
    """Siapa yang meminta, dan role mana yang berlaku saat ini."""
    session: LoginSession
    user: User
    school_id: uuid.UUID | None      # sekolah aktif (menu Ganti Sekolah)
    schools: list[School]            # sekolah yang boleh dipilih
    roles: list[UserRole]            # role platform/yayasan + role di sekolah aktif
    billing: str = "ok"              # keterlambatan langganan: ok | warning | read_only | hidden | blocked
    overdue: list = field(default_factory=list)  # tagihan yang menyebabkannya

    def has(self, role: str) -> bool:
        return any(r.role == role for r in self.roles)


def context_any(pair=Depends(current_session), db: Session = Depends(get_db)) -> Ctx:
    session, user = pair
    ids = {r.school_id for r in user.roles if r.role in SCHOOL_ROLES}
    # Sekolah nonaktif, atau yayasannya nonaktif, tidak memberi hak apa pun.
    schools = list(db.scalars(
        select(School).outerjoin(Foundation, Foundation.id == School.foundation_id)
        .where(School.id.in_(ids), School.status == "active",
               (School.foundation_id.is_(None)) | (Foundation.status == "active"))
        .order_by(School.code)))
    # SUB-05: sekolah atau yayasan yang menunggak 14 hari tidak bisa dibuka.
    foundations = {r.foundation_id for r in user.roles if r.role == FA}
    late_schools, late_foundations = billing.arrears(db, [s.id for s in schools], foundations)
    blocked = {i for late in (late_schools, late_foundations) for i, (level, _) in late.items() if level == "blocked"}
    was_member = bool(schools)
    schools = [s for s in schools if s.id not in blocked]
    usable = [s.id for s in schools]
    school_id = session.active_school_id if session.active_school_id in usable else (usable[0] if usable else None)
    active_foundations = set(db.scalars(select(Foundation.id).where(Foundation.status == "active")))
    roles = [r for r in user.roles
             if (r.role in SCHOOL_ROLES and r.school_id == school_id and school_id)
             or (r.role == FA and r.foundation_id in active_foundations - blocked)
             or r.role in (SA, PM)]
    late = [late_schools[school_id]] if school_id in late_schools else []
    late += [state for i, state in late_foundations.items() if i not in blocked]
    level = billing.worst(level for level, _ in late)
    if not roles and (was_member or foundations) and blocked:
        level = "blocked"
    return Ctx(session, user, school_id, schools, roles, level, [invoice for _, invoice in late])


PAYING = ("/auth/", "/invoices", "/subscriptions", "/billing")  # tetap terbuka supaya tagihannya bisa dilihat


def context(request: Request, ctx: Ctx = Depends(context_any)) -> Ctx:
    """Password sementara harus diganti dulu, dan langganan yang menunggak dibatasi (PRD 3.2.1)."""
    if ctx.user.must_change_password:
        fail(403, "must_change_password")
    if ctx.billing != "ok" and not ctx.has(SA) and not request.url.path.startswith(PAYING):
        if ctx.billing == "blocked":
            fail(403, "suspended")
        if ctx.billing == "hidden":
            fail(403, "data_hidden")
        if ctx.billing == "read_only" and request.method in ("POST", "PUT", "DELETE"):
            fail(403, "read_only")
    return ctx


def assigned_students(teacher_id: uuid.UUID, school_id: uuid.UUID | None):
    """RBAC-04: siswa di kelas yang sedang diajar guru ini, di sekolah ini."""
    return (select(ClassStudent.user_id)
            .join(SchoolClass, SchoolClass.id == ClassStudent.class_id)
            .join(ClassTeacher, ClassTeacher.class_id == SchoolClass.id)
            .join(UserRole, (UserRole.user_id == ClassStudent.user_id) & (UserRole.role == "student")
                  & (UserRole.school_id == SchoolClass.school_id))
            .where(ClassTeacher.user_id == teacher_id, ClassTeacher.ended_at.is_(None),
                   ClassStudent.ended_at.is_(None), SchoolClass.school_id == school_id))


def foundation_ids(ctx: Ctx) -> set[uuid.UUID]:
    return {r.foundation_id for r in ctx.roles if r.role == FA}


def foundation_schools(db: Session, ctx: Ctx) -> set[uuid.UUID]:
    ids = foundation_ids(ctx)
    return set(db.scalars(select(School.id).where(School.foundation_id.in_(ids)))) if ids else set()


def transfer_school(db: Session, ctx: Ctx) -> uuid.UUID | None:
    """ORG-06: sekolah berdiri sendiri yang diwakili Admin Sekolah ini. Admin terbatas tidak bisa mewakili."""
    if any(r.role == AD and not r.limits for r in ctx.roles):
        school = db.get(School, ctx.school_id)
        if not school.foundation_id:
            return school.id
    return None


ALL = "all"


def usable_foundation(db: Session, foundation_id: uuid.UUID | None) -> bool:
    row = db.get(Foundation, foundation_id) if foundation_id else None
    return bool(row) and row.status == "active"


def usable_school(db: Session, school_id: uuid.UUID | None) -> bool:
    """Aktif, dan yayasannya (bila ada) juga aktif. Yang nonaktif tidak bisa dipilih untuk data baru."""
    row = db.get(School, school_id) if school_id else None
    return bool(row) and row.status == "active" and (not row.foundation_id or usable_foundation(db, row.foundation_id))


def scope(db: Session, ctx: Ctx, feature: str, action: str):
    """None = tidak punya hak. ALL = semua sekolah. Selain itu: himpunan id sekolah yang boleh."""
    allowed = [r for r in ctx.roles if action in MATRIX.get(feature, {}).get(r.role, "")]
    if not allowed:
        return None
    if any(r.role == SA for r in allowed):
        return ALL
    schools = {r.school_id for r in allowed if r.school_id}
    if any(r.role == FA for r in allowed):
        schools |= foundation_schools(db, ctx)
    return schools


def permissions(db: Session, ctx: Ctx) -> dict[str, str]:
    """Untuk menampilkan menu. Keamanan tetap ditegakkan di setiap endpoint."""
    result = {}
    for feature, row in MATRIX.items():
        letters = "".join(c for c in "CRUDA" if any(c in row.get(r.role, "") for r in ctx.roles))
        if letters:
            result[feature] = letters
    if ctx.has(SA) or ctx.has(FA) or transfer_school(db, ctx):
        result["transfers"] = "CRU"  # rinciannya per pihak, lihat routers/transfers.py
    return result


def deny(db: Session, request: Request, ctx: Ctx, action: str, *, target=None):
    """Akses ditolak selalu tercatat (PRD 6.2). Jawaban sama untuk 'tidak ada' dan 'bukan milikmu'."""
    db.rollback()
    audit(db, request, action, "denied", actor=ctx.user.id, target=target, school=ctx.school_id)
    db.commit()
    fail(403, "forbidden")
