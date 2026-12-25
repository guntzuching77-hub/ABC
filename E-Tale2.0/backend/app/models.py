"""Tabel E-TALE (Sprint 1–5). Semua ID memakai UUID."""
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (LargeBinary, CheckConstraint, DateTime, ForeignKey, Index, Numeric, Sequence, String, Text,
                        UniqueConstraint, event, inspect, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from .db import Base

SCHOOL_ROLES = ("student", "teacher", "parent", "school_admin", "principal")
ROLES = SCHOOL_ROLES + ("foundation", "super_admin", "material_creator")


def now() -> datetime:
    return datetime.now(timezone.utc)


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def user_fk(**kw):
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), **kw)


class Stamped:
    """Siapa dan kapan membuat serta terakhir mengubah data. Kosong = dibuat oleh sistem."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, server_default=text("now()"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, server_default=text("now()"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    TRACKED: tuple[str, ...] = ("name", "status")  # kolom yang dihitung sebagai "diubah"


@event.listens_for(Session, "before_flush")
def stamp(session, *_):
    actor, moment = session.info.get("actor"), now()
    for row in session.new:
        if isinstance(row, Stamped):
            row.created_by = row.updated_by = actor
            row.created_at = row.updated_at = moment
    for row in session.dirty:
        if isinstance(row, Stamped) and any(inspect(row).attrs[f].history.has_changes() for f in row.TRACKED):
            row.updated_at, row.updated_by = moment, actor


def touch(row: Stamped, actor: uuid.UUID) -> None:
    """Untuk perubahan di tabel terkait, misalnya role atau anggota kelas."""
    row.updated_at, row.updated_by = now(), actor


def code_column(sequence: str, prefix: str, width: int):
    Sequence(sequence, metadata=Base.metadata)
    return mapped_column(String(20), unique=True,
                         server_default=text(f"'{prefix}-' || lpad(nextval('{sequence}')::text, {width}, '0')"))


class User(Stamped, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email IS NOT NULL OR phone IS NOT NULL", name="email_or_phone"),
        CheckConstraint("status IN ('active','inactive')", name="user_status"),
    )
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = code_column("user_code_seq", "USR", 6)
    TRACKED = ("name", "status", "email", "phone")
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    phone: Mapped[str | None] = mapped_column(String(20), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="active")
    failed_count: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    must_change_password: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    roles: Mapped[list["UserRole"]] = relationship(cascade="all, delete-orphan", lazy="selectin")

    def has_role(self, role: str) -> bool:
        return any(r.role == role for r in self.roles)


class Foundation(Stamped, Base):
    __tablename__ = "foundations"
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(10), default="active")
    # Data pengurus (foto miliknya) dan logo yayasan, semuanya boleh kosong.
    full_name: Mapped[str | None] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(254))
    address: Mapped[str | None] = mapped_column(String(255))
    photo: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    photo_type: Mapped[str | None] = mapped_column(String(20))
    logo: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    logo_type: Mapped[str | None] = mapped_column(String(20))
    PROFILE = ("full_name", "phone", "email", "address")
    TRACKED = ("name", "status", *PROFILE)


class School(Stamped, Base):
    __tablename__ = "schools"
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(10), default="active")
    # Kosong = sekolah berdiri sendiri (BR-02).
    foundation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("foundations.id"), index=True)
    # Profil sekolah, semuanya boleh kosong.
    npsn: Mapped[str | None] = mapped_column(String(8))
    level: Mapped[str | None] = mapped_column(String(10))
    ownership: Mapped[str | None] = mapped_column(String(10))
    accreditation: Mapped[str | None] = mapped_column(String(10))
    permit_number: Mapped[str | None] = mapped_column(String(100))
    permit_date: Mapped[date | None]
    address: Mapped[str | None] = mapped_column(String(255))
    village: Mapped[str | None] = mapped_column(String(80))
    district: Mapped[str | None] = mapped_column(String(80))
    city: Mapped[str | None] = mapped_column(String(80))
    province: Mapped[str | None] = mapped_column(String(80))
    postal_code: Mapped[str | None] = mapped_column(String(5))
    phone: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(254))
    website: Mapped[str | None] = mapped_column(String(200))
    principal_name: Mapped[str | None] = mapped_column(String(120))
    contact_name: Mapped[str | None] = mapped_column(String(120))
    contact_phone: Mapped[str | None] = mapped_column(String(20))
    # Logo disimpan di database agar ikut backup; tidak dimuat saat membuat daftar.
    logo: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    logo_type: Mapped[str | None] = mapped_column(String(20))
    PROFILE = ("npsn", "level", "ownership", "accreditation", "permit_number", "permit_date", "address", "village",
               "district", "city", "province", "postal_code", "phone", "email", "website", "principal_name",
               "contact_name", "contact_phone", "color")
    # Identitas sekolah (ORG-05). Subdomain hanya ditetapkan Super Admin.
    color: Mapped[str | None] = mapped_column(String(7))
    subdomain: Mapped[str | None] = mapped_column(String(40), unique=True)
    TRACKED = ("name", "status", "foundation_id", "subdomain", *PROFILE)


class SchoolSettings(Stamped, Base):
    """ORG-04. Baris belum ada = semua nilai bawaan."""
    __tablename__ = "school_settings"
    FIELDS = ("teacher_materials", "assessment_repeats", "selling", "shared_teacher", "fee_cycle", "fee_skills")
    BILLING = ("selling", "shared_teacher", "fee_cycle", "fee_skills")  # memengaruhi tagihan: hanya Super Admin
    TRACKED = FIELDS
    school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id", ondelete="CASCADE"), primary_key=True)
    teacher_materials: Mapped[bool] = mapped_column(default=False)
    assessment_repeats: Mapped[int] = mapped_column(default=1)
    selling: Mapped[str] = mapped_column(String(10), default="package")      # package | skill
    shared_teacher: Mapped[str] = mapped_column(String(10), default="each")  # each = satu akun per sekolah | once
    fee_cycle: Mapped[str] = mapped_column(String(10), default="monthly")    # biaya belajar siswa: monthly | yearly
    fee_skills: Mapped[str] = mapped_column(String(80), default="")          # skill yang dijual bila selling = skill


class FoundationTransfer(Stamped, Base):
    """ORG-06: sekolah pindah yayasan setelah pihak asal dan tujuan sama-sama setuju."""
    __tablename__ = "foundation_transfers"
    __table_args__ = (
        Index("uq_one_pending_transfer", "school_id", unique=True, postgresql_where=text("status = 'pending'")),
        CheckConstraint("status IN ('pending','approved','rejected','cancelled')", name="transfer_status"),
        CheckConstraint("status <> 'approved' OR (from_at IS NOT NULL AND to_at IS NOT NULL)",
                        name="transfer_both_approved"),
        CheckConstraint("from_foundation_id IS DISTINCT FROM to_foundation_id", name="transfer_moves"),
    )
    TRACKED = ("status", "from_at", "to_at")
    id: Mapped[uuid.UUID] = pk()
    school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id"), index=True)
    from_foundation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("foundations.id"))  # kosong = berdiri sendiri
    to_foundation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("foundations.id"))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    requested_as: Mapped[str] = mapped_column(String(10))  # platform | from
    note: Mapped[str | None] = mapped_column(String(255))
    reject_reason: Mapped[str | None] = mapped_column(String(255))  # wajib saat ditolak
    from_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    from_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    to_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    to_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = (
        UniqueConstraint("user_id", "role", "school_id", "foundation_id", postgresql_nulls_not_distinct=True),
        CheckConstraint("role IN (%s)" % ",".join(f"'{r}'" for r in ROLES), name="role_name"),
        # Setiap role wajib punya cakupan yang benar.
        CheckConstraint("(role IN (%s)) = (school_id IS NOT NULL)" % ",".join(f"'{r}'" for r in SCHOOL_ROLES),
                        name="role_school_scope"),
        # Siswa hanya aktif di satu sekolah (PRD 2.3).
        Index("uq_one_school_per_student", "user_id", unique=True, postgresql_where=text("role = 'student'")),
        CheckConstraint("(role = 'foundation') = (foundation_id IS NOT NULL)", name="role_foundation_scope"),
    )
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk(index=True)
    role: Mapped[str] = mapped_column(String(20))
    school_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("schools.id"))
    foundation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("foundations.id"))
    # School Admin terbatas: role yang boleh dikelolanya, dipisah koma. Kosong = penuh.
    limits: Mapped[str | None] = mapped_column(String(120))


class EducationLevel(Stamped, Base):
    """ORG-01: master jenjang. Tanpa rentang grade untuk jenjang seperti playgroup atau S1."""
    __tablename__ = "education_levels"
    __table_args__ = (CheckConstraint("(grade_from IS NULL AND grade_to IS NULL) OR "
                                      "(grade_from >= 1 AND grade_to <= 12 AND grade_from <= grade_to)",
                                      name="level_grades"),)
    TRACKED = ("name", "status", "grade_from", "grade_to")
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = mapped_column(String(10), unique=True)
    name: Mapped[str] = mapped_column(String(60))
    grade_from: Mapped[int | None]
    grade_to: Mapped[int | None]
    status: Mapped[str] = mapped_column(String(10), default="active")

    def fits(self, grade: int | None) -> bool:
        if self.grade_from is None:
            return grade is None
        return grade is not None and self.grade_from <= grade <= self.grade_to


class SchoolClass(Stamped, Base):
    __tablename__ = "classes"
    __table_args__ = (UniqueConstraint("school_id", "name"),
                      CheckConstraint("grade BETWEEN 1 AND 12", name="class_grade"))
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = code_column("class_code_seq", "KLS", 4)
    TRACKED = ("name", "grade", "level_id")
    school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id"))
    name: Mapped[str] = mapped_column(String(60))
    level_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("education_levels.id"), index=True)
    grade: Mapped[int | None]
    level: Mapped[EducationLevel] = relationship(lazy="joined")


class Membership:
    """Riwayat disimpan: keluar dari kelas = ended_at diisi, baris tidak dihapus."""
    id: Mapped[uuid.UUID] = pk()
    class_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("classes.id"), index=True)
    user_id: Mapped[uuid.UUID] = user_fk(index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ClassStudent(Membership, Base):
    __tablename__ = "class_students"


class ClassTeacher(Membership, Base):
    __tablename__ = "class_teachers"


class ParentChild(Base):
    __tablename__ = "parent_children"
    parent_id: Mapped[uuid.UUID] = user_fk(primary_key=True)
    student_id: Mapped[uuid.UUID] = user_fk(primary_key=True)


class StudentProfile(Stamped, Base):
    """ORG-07. Semua boleh kosong. Data pribadi anak: tidak ditampilkan ke Super Admin (SYS-12)."""
    __tablename__ = "student_profiles"
    FIELDS = ("nisn", "gender", "birth_date", "toefl_type", "toefl_score", "toefl_date")
    TRACKED = FIELDS
    user_id: Mapped[uuid.UUID] = user_fk(primary_key=True)
    nisn: Mapped[str | None] = mapped_column(String(10), unique=True)
    gender: Mapped[str | None] = mapped_column(String(1))
    birth_date: Mapped[date | None]
    toefl_type: Mapped[str | None] = mapped_column(String(10))
    toefl_score: Mapped[float | None] = mapped_column(Numeric(4, 1, asdecimal=False))
    toefl_date: Mapped[date | None]
    certificate: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    certificate_type: Mapped[str | None] = mapped_column(String(20))


# Naik setiap kali isi teks persetujuan berubah. 2: penilaian otomatis oleh layanan di luar negeri (Sprint 12).
CONSENT_VERSION = 2


class Consent(Base):
    """SEC-04: persetujuan orang tua. Baris terbaru yang berlaku."""
    __tablename__ = "consents"
    id: Mapped[uuid.UUID] = pk()
    student_id: Mapped[uuid.UUID] = user_fk(index=True)
    granted: Mapped[bool]
    version: Mapped[int] = mapped_column(default=CONSENT_VERSION, server_default=text("1"))  # teks yang disetujui
    by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class LoginSession(Base):
    __tablename__ = "login_sessions"
    id: Mapped[uuid.UUID] = pk()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[uuid.UUID] = user_fk(index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    active_school_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("schools.id"))


class ResetCode(Base):
    __tablename__ = "reset_codes"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk(index=True)
    kind: Mapped[str] = mapped_column(String(10))  # otp (siswa) | admin | link
    code_hash: Mapped[str] = mapped_column(String(64), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MfaSecret(Base):
    __tablename__ = "mfa_secrets"
    user_id: Mapped[uuid.UUID] = user_fk(primary_key=True)
    secret_encrypted: Mapped[str] = mapped_column(Text)
    recovery_code_hashes: Mapped[str] = mapped_column(Text, default="")
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_step: Mapped[int] = mapped_column(default=0)  # menolak kode yang dipakai ulang


class AuditLog(Base):
    """Hanya bisa ditambah (dijaga trigger database). Tanpa password atau OTP."""
    __tablename__ = "audit_logs"
    id: Mapped[uuid.UUID] = pk()
    time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    actor_id: Mapped[uuid.UUID | None]
    action: Mapped[str] = mapped_column(String(40))
    target_id: Mapped[uuid.UUID | None]
    school_id: Mapped[uuid.UUID | None]
    ip: Mapped[str | None] = mapped_column(String(64))
    result: Mapped[str] = mapped_column(String(20))
    actor_role: Mapped[str | None] = mapped_column(String(80))
    detail: Mapped[dict | None] = mapped_column(JSONB)  # nilai sebelum/sesudah; tanpa password atau OTP
