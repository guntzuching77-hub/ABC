"""Tabel Sprint 7, 9, dan 10: materi, katalog, lisensi, media, bank soal, assessment."""
import uuid
from datetime import date, datetime

from sqlalchemy import (BigInteger, CheckConstraint, ForeignKey, Index, Numeric, String, Text, UniqueConstraint, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .models import Stamped, code_column, now, pk, user_fk
from .models_billing import SKILLS, moment, money, one_of, person

VERSION_STATUS = ("draft", "submitted", "approved", "published", "rejected", "archived")
QUESTION_KINDS = ("multiple_choice", "true_false", "fill", "match", "order", "essay", "recording")
ATTEMPT_MODES = ("class", "placement", "practice", "check")


class Subcompetency(Stamped, Base):
    """MAT-02. is_draft = belum disahkan ahli bahasa Inggris (PRD 7.13)."""
    __tablename__ = "subcompetencies"
    __table_args__ = (CheckConstraint(one_of("skill", SKILLS), name="subcompetency_skill"),
                      UniqueConstraint("skill", "name"))
    TRACKED = ("name", "is_draft", "status")
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = mapped_column(String(20), unique=True)
    skill: Mapped[str] = mapped_column(String(12))
    name: Mapped[str] = mapped_column(String(120))
    is_draft: Mapped[bool] = mapped_column(default=True)
    status: Mapped[str] = mapped_column(String(10), default="active")


class Objective(Stamped, Base):
    __tablename__ = "objectives"
    TRACKED = ("name", "is_draft", "status")
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = mapped_column(String(20), unique=True)
    subcompetency_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("subcompetencies.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    is_draft: Mapped[bool] = mapped_column(default=True)
    status: Mapped[str] = mapped_column(String(10), default="active")
    subcompetency: Mapped[Subcompetency] = relationship(lazy="joined", innerjoin=True)


class CreatorProfile(Stamped, Base):
    """MKT-01. Nama tampil dilihat umum; rekening hanya untuk Super Admin dan pembuatnya sendiri."""
    __tablename__ = "creator_profiles"
    __table_args__ = (CheckConstraint(one_of("status", ("pending", "approved", "rejected")), name="creator_status"),)
    FIELDS = ("display_name", "kind", "bank_name", "bank_account", "bank_holder")
    TRACKED = (*FIELDS, "status")
    user_id: Mapped[uuid.UUID] = user_fk(primary_key=True)
    display_name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(20))  # training_center | teacher | writer
    bank_name: Mapped[str | None] = mapped_column(String(80))
    bank_account: Mapped[str | None] = mapped_column(String(40))
    bank_holder: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    reject_reason: Mapped[str | None] = mapped_column(String(255))


class Material(Stamped, Base):
    """Pemilik materi. Isinya ada di MaterialVersion; live_id adalah versi yang sedang dipakai."""
    __tablename__ = "materials"
    __table_args__ = (
        CheckConstraint("(owner = 'platform' AND school_id IS NULL AND creator_id IS NULL) OR "
                        "(owner = 'school' AND school_id IS NOT NULL AND creator_id IS NULL) OR "
                        "(owner = 'creator' AND creator_id IS NOT NULL AND school_id IS NULL)", name="material_owner"),
        CheckConstraint("owner = 'platform' OR NOT is_standard", name="material_standard"),
    )
    TRACKED = ("status", "is_standard", "is_promoted", "live_id")
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = code_column("material_code_seq", "MTR", 5)
    owner: Mapped[str] = mapped_column(String(10))
    school_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("schools.id"), index=True)
    creator_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    author_id: Mapped[uuid.UUID | None] = person()
    status: Mapped[str] = mapped_column(String(10), default="active")
    is_standard: Mapped[bool] = mapped_column(default=False)  # berlaku di semua kelas tanpa lisensi
    is_promoted: Mapped[bool] = mapped_column(default=False)
    live_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("material_versions.id", use_alter=True, name="fk_material_live"))
    live: Mapped["MaterialVersion | None"] = relationship(foreign_keys=[live_id], post_update=True)


class MaterialVersion(Stamped, Base):
    __tablename__ = "material_versions"
    __table_args__ = (
        UniqueConstraint("material_id", "number"),
        CheckConstraint(one_of("status", VERSION_STATUS), name="version_status"),
        CheckConstraint("price >= 0 AND difficulty BETWEEN 1 AND 10", name="version_values"),
        # Paling banyak satu versi yang sedang dikerjakan atau diperiksa per materi.
        Index("uq_open_version", "material_id", unique=True,
              postgresql_where=text("status IN ('draft','submitted','approved','rejected')")),
    )
    TRACKED = ("title", "summary", "content", "price", "objective_id", "difficulty", "status")
    id: Mapped[uuid.UUID] = pk()
    material_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("materials.id", ondelete="CASCADE"), index=True)
    number: Mapped[int]
    status: Mapped[str] = mapped_column(String(10), default="draft")
    title: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str | None] = mapped_column(String(500))
    objective_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("objectives.id"), index=True)
    difficulty: Mapped[int]
    content: Mapped[list] = mapped_column(JSONB, default=list)
    price: Mapped[int] = money(default=0)  # per siswa aktif per bulan; hanya untuk materi Pembuat
    submitted_at: Mapped[datetime | None] = moment()
    reviewed_at: Mapped[datetime | None] = moment()
    reviewed_by: Mapped[uuid.UUID | None] = person()
    reject_reason: Mapped[str | None] = mapped_column(String(500))
    published_at: Mapped[datetime | None] = moment()
    archived_at: Mapped[datetime | None] = moment()
    # Tanpa innerjoin: versi juga dipakai lewat outer join, dan inner join akan membuang materi tanpa draf.
    objective: Mapped[Objective] = relationship(lazy="joined")


class Product(Stamped, Base):
    """MKT-05: yang dijual Super Admin ke sekolah. Empat model lisensi PRD 3.4."""
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint(one_of("model", ("monthly", "package", "level", "school")), name="product_model"),
        CheckConstraint("(model = 'level') = (level_id IS NOT NULL)", name="product_level"),
        CheckConstraint("price >= 0 AND (NOT per_user OR model = 'monthly')", name="product_price"),
    )
    TRACKED = ("name", "description", "price", "per_user", "status", "is_promoted")
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(String(500))
    model: Mapped[str] = mapped_column(String(10))
    level_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("education_levels.id"))
    price: Mapped[int] = money()  # per bulan
    per_user: Mapped[bool] = mapped_column(default=False)
    is_promoted: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(String(10), default="active")


class ProductMaterial(Base):
    __tablename__ = "product_materials"
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), primary_key=True)
    material_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("materials.id"), primary_key=True)


class License(Stamped, Base):
    """Produk yang dibeli sekolah, atau materi Pembuat yang dipakai sekolah (dibayar lewat tagihan siswa)."""
    __tablename__ = "licenses"
    __table_args__ = (
        CheckConstraint("(product_id IS NULL) <> (material_id IS NULL)", name="license_what"),
        CheckConstraint(one_of("status", ("pending", "active", "rejected", "ended")), name="license_status"),
        Index("uq_live_license", "school_id", "product_id", "material_id", unique=True,
              postgresql_where=text("status IN ('pending','active')"), postgresql_nulls_not_distinct=True),
    )
    TRACKED = ("status", "price", "contract_until")
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = code_column("license_code_seq", "LIS", 5)
    school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id"), index=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("products.id"))
    material_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("materials.id"))
    price: Mapped[int] = money(default=0)  # harga produk saat disetujui; berlaku selama kontrak
    status: Mapped[str] = mapped_column(String(10), default="pending")
    note: Mapped[str | None] = mapped_column(String(255))
    reject_reason: Mapped[str | None] = mapped_column(String(255))
    decided_by: Mapped[uuid.UUID | None] = person()
    started_on: Mapped[date | None]
    ended_on: Mapped[date | None]
    contract_until: Mapped[date | None]


class LicenseClass(Base):
    """Materi Pembuat hanya untuk kelas ini. Tanpa baris = semua siswa sekolah."""
    __tablename__ = "license_classes"
    license_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("licenses.id", ondelete="CASCADE"), primary_key=True)
    class_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), primary_key=True)


class MaterialView(Base):
    """Siapa pernah membuka materi: syarat memberi rating."""
    __tablename__ = "material_views"
    material_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("materials.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = user_fk(primary_key=True)
    first_at: Mapped[datetime] = moment(default=now)
    last_at: Mapped[datetime] = moment(default=now)


class MaterialRating(Base):
    __tablename__ = "material_ratings"
    __table_args__ = (CheckConstraint("stars BETWEEN 1 AND 5", name="rating_stars"),)
    material_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("materials.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = user_fk(primary_key=True)
    stars: Mapped[int]
    at: Mapped[datetime] = moment(default=now)


class MaterialShare(Stamped, Base):
    """MAT-05: berbagi materi sekolah tanpa lisensi, setelah pihak pemberi dan penerima setuju."""
    __tablename__ = "material_shares"
    __table_args__ = (
        CheckConstraint(one_of("status", ("pending", "active", "rejected", "ended")), name="share_status"),
        CheckConstraint("status <> 'active' OR (from_at IS NOT NULL AND to_at IS NOT NULL)", name="share_both"),
        Index("uq_live_share", "material_id", "to_school_id", unique=True,
              postgresql_where=text("status IN ('pending','active')")),
    )
    TRACKED = ("status", "from_at", "to_at")
    id: Mapped[uuid.UUID] = pk()
    material_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("materials.id", ondelete="CASCADE"), index=True)
    to_school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id"), index=True)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    reject_reason: Mapped[str | None] = mapped_column(String(255))
    from_at: Mapped[datetime | None] = moment()
    from_by: Mapped[uuid.UUID | None] = person()
    to_at: Mapped[datetime | None] = moment()
    to_by: Mapped[uuid.UUID | None] = person()


class Question(Stamped, Base):
    """ASM-01. data berisi pilihan dan kunci; kunci tidak pernah dikirim ke siswa."""
    __tablename__ = "questions"
    __table_args__ = (
        CheckConstraint(one_of("kind", QUESTION_KINDS), name="question_kind"),
        CheckConstraint(one_of("status", ("draft", "submitted", "published", "rejected", "inactive")),
                        name="question_status"),
        CheckConstraint("difficulty BETWEEN 1 AND 10 AND points BETWEEN 1 AND 100", name="question_values"),
        Index("ix_question_pool", "status", "objective_id", "difficulty"),
    )
    TRACKED = ("prompt", "data", "objective_id", "difficulty", "points", "status")
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = code_column("question_code_seq", "SOAL", 6)
    school_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("schools.id"), index=True)  # kosong = platform
    author_id: Mapped[uuid.UUID | None] = person()
    kind: Mapped[str] = mapped_column(String(20))
    objective_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("objectives.id"))
    difficulty: Mapped[int]
    points: Mapped[int] = mapped_column(default=1)
    prompt: Mapped[str] = mapped_column(Text)
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    media_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("media.id", ondelete="SET NULL", use_alter=True, name="fk_question_media"))
    status: Mapped[str] = mapped_column(String(10), default="draft")
    reject_reason: Mapped[str | None] = mapped_column(String(500))
    reviewed_by: Mapped[uuid.UUID | None] = person()
    objective: Mapped[Objective] = relationship(lazy="joined", innerjoin=True)


class Assessment(Stamped, Base):
    __tablename__ = "assessments"
    __table_args__ = (CheckConstraint(one_of("status", ("draft", "open", "closed")), name="assessment_status"),)
    TRACKED = ("title", "note", "status", "opens_at", "closes_at", "sections")
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = code_column("assessment_code_seq", "ASM", 5)
    school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id"), index=True)
    author_id: Mapped[uuid.UUID | None] = person()
    title: Mapped[str] = mapped_column(String(160))
    note: Mapped[str | None] = mapped_column(String(500))
    # [{skill, minutes, count, min_difficulty, max_difficulty, subcompetency_id}]
    sections: Mapped[list] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(String(10), default="draft")
    opens_at: Mapped[datetime | None] = moment()
    closes_at: Mapped[datetime | None] = moment()


class AssessmentClass(Base):
    __tablename__ = "assessment_classes"
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), primary_key=True)
    class_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("classes.id"), primary_key=True)


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (UniqueConstraint("assessment_id", "student_id", "number"),
                      CheckConstraint(one_of("status", ("in_progress", "submitted")), name="attempt_status"),
                      CheckConstraint(one_of("mode", ATTEMPT_MODES), name="attempt_mode"),
                      CheckConstraint("(mode = 'class') = (assessment_id IS NOT NULL)", name="attempt_assessment"),
                      Index("uq_running_adaptive", "student_id", "mode", "skill", unique=True,
                            postgresql_where=text("status = 'in_progress' AND mode <> 'class'")),
                      Index("ix_attempt_submitted", "school_id", "submitted_at"),
                      Index("uq_running_attempt", "assessment_id", "student_id", unique=True,
                            postgresql_where=text("status = 'in_progress'")))
    id: Mapped[uuid.UUID] = pk()
    # class: assessment dari guru. placement, practice, check: soal dipilih mesin satu per satu (Sprint 11-14).
    mode: Mapped[str] = mapped_column(String(10), default="class", server_default="class")
    assessment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assessments.id"), index=True)
    skill: Mapped[str | None] = mapped_column(String(12))
    subcompetency_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("subcompetencies.id"))
    # Hanya untuk mode adaptif: {current, level, config_id, reason}
    state: Mapped[dict | None] = mapped_column(JSONB)
    late: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    processed_at: Mapped[datetime | None] = moment()  # hasilnya sudah dipakai mesin adaptif
    student_id: Mapped[uuid.UUID] = user_fk(index=True)
    school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id"), index=True)
    number: Mapped[int]
    status: Mapped[str] = mapped_column(String(12), default="in_progress")
    # [{skill, minutes, started_at, deadline, finished_at}] mengikuti urutan bagian
    sections: Mapped[list] = mapped_column(JSONB)
    started_at: Mapped[datetime] = moment(default=now)
    submitted_at: Mapped[datetime | None] = moment()
    # {skill: {score: 0-100 atau null, pending: jumlah soal yang belum dinilai}}
    scores: Mapped[dict | None] = mapped_column(JSONB)


class Answer(Base):
    """Satu soal dalam satu attempt, beserta salinan soalnya saat dikerjakan."""
    __tablename__ = "answers"
    attempt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("attempts.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    section: Mapped[int]
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("questions.id"), index=True)
    subcompetency_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("subcompetencies.id"), index=True)
    helped: Mapped[bool] = mapped_column(default=False, server_default=text("false"))  # memakai petunjuk
    snapshot: Mapped[dict] = mapped_column(JSONB)  # termasuk kunci: jangan dikirim utuh ke siswa
    reason: Mapped[str] = mapped_column(String(200))  # alasan soal ini dipilih (FR-AL-05)
    response: Mapped[dict | None] = mapped_column(JSONB)
    seq: Mapped[int] = mapped_column(BigInteger, default=0)  # simpanan lama yang datang terlambat diabaikan
    saved_at: Mapped[datetime | None] = moment()
    score: Mapped[float | None] = mapped_column(Numeric(5, 4, asdecimal=False))  # 0..1; kosong = belum dinilai


class Media(Base):
    """MAT-03. File ada di penyimpanan (folder lokal atau S3); tabel ini memegang hak aksesnya."""
    __tablename__ = "media"
    __table_args__ = (
        CheckConstraint("num_nonnulls(material_id, question_id, attempt_id) = 1", name="media_owner"),
        CheckConstraint(one_of("kind", ("image", "audio", "video", "animation", "recording")), name="media_kind"),
        CheckConstraint(one_of("status", ("processing", "ready", "failed")), name="media_status"),
    )
    id: Mapped[uuid.UUID] = pk()
    kind: Mapped[str] = mapped_column(String(10))
    material_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("materials.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    attempt_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("attempts.id", ondelete="CASCADE"), index=True)
    uploaded_by: Mapped[uuid.UUID | None] = person()
    status: Mapped[str] = mapped_column(String(10), default="processing")
    mime: Mapped[str | None] = mapped_column(String(40))
    size: Mapped[int | None] = money()
    low_size: Mapped[int | None] = money()
    seconds: Mapped[float | None] = mapped_column(Numeric(8, 2, asdecimal=False))
    created_at: Mapped[datetime] = moment(default=now)
