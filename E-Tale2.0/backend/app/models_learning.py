"""Tabel Sprint 11 sampai 17: tugas, pesan, rubric, mesin adaptif, notifikasi, dan arsip."""
import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, String, Text, UniqueConstraint, func, text, tuple_
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base
from .models import Stamped, code_column, now, pk, user_fk
from .models_billing import moment, one_of, person

CONFIG_KINDS = ("engine", "speaking", "writing")
STATES = ("NOT_STARTED", "INITIAL_ASSESSMENT", "PROFILE_UPDATE", "EVIDENCE_PENDING", "LEARNING", "PRACTICE", "ASSESSMENT",
          "FEEDBACK", "REINFORCEMENT", "MASTERED", "REVIEW")


class ConfigVersion(Stamped, Base):
    """ADP-04, RUB-01: parameter mesin dan rubric. Versi lama tidak pernah diubah; perubahan membuat versi baru."""
    __tablename__ = "config_versions"
    __table_args__ = (UniqueConstraint("kind", "number"), CheckConstraint(one_of("kind", CONFIG_KINDS), name="config_kind"))
    TRACKED = ("approved_at",)
    id: Mapped[uuid.UUID] = pk()
    kind: Mapped[str] = mapped_column(String(10))
    number: Mapped[int]
    values: Mapped[dict] = mapped_column(JSONB)
    effective_at: Mapped[datetime] = moment(default=now)
    reason: Mapped[str] = mapped_column(String(500))
    # REL-04: kosong = nilai pilot yang belum disahkan ahli (PRD 7.13).
    approved_at: Mapped[datetime | None] = moment()
    approved_by: Mapped[str | None] = mapped_column(String(120))  # nama ahli yang mengesahkan
    approved_note: Mapped[str | None] = mapped_column(String(500))


class Prerequisite(Base):
    """ADP-02: prasyarat antar subkompetensi. Kosong sampai ahli mengisinya (PRD 7.14)."""
    __tablename__ = "prerequisites"
    __table_args__ = (CheckConstraint("subcompetency_id <> requires_id", name="prerequisite_self"),)
    subcompetency_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("subcompetencies.id", ondelete="CASCADE"), primary_key=True)
    requires_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("subcompetencies.id", ondelete="CASCADE"), primary_key=True)


class LearnerProfile(Base):
    """ADP-01: jawaban pertanyaan awal. Hanya memengaruhi tema dan urutan, bukan level (PRD 7.3)."""
    __tablename__ = "learner_profiles"
    student_id: Mapped[uuid.UUID] = user_fk(primary_key=True)
    goals: Mapped[list] = mapped_column(JSONB, default=list)
    focus: Mapped[list] = mapped_column(JSONB, default=list)       # skill yang ingin ditingkatkan
    confidence: Mapped[dict] = mapped_column(JSONB, default=dict)  # {skill: 1-5}
    answered_at: Mapped[datetime] = moment(default=now)


class LearnerState(Base):
    """ADP-03: posisi siswa di satu subkompetensi. Hanya berubah lewat adaptive.fsm."""
    __tablename__ = "learner_states"
    __table_args__ = (CheckConstraint(one_of("state", STATES), name="learner_state"),
                      CheckConstraint("level BETWEEN 1 AND 10", name="learner_level"),
                      Index("ix_learner_mastered", "subcompetency_id", "state"))
    student_id: Mapped[uuid.UUID] = user_fk(primary_key=True)
    subcompetency_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("subcompetencies.id"), primary_key=True)
    state: Mapped[str] = mapped_column(String(20), default="NOT_STARTED")
    level: Mapped[int | None]
    level_since: Mapped[datetime | None] = moment()  # bukti sebelum perubahan level terakhir tidak dihitung lagi
    # Bukti ringkas dari assessment terakhir: {score, items, attempt_id, at, pending}
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)
    failures: Mapped[int] = mapped_column(default=0)  # assessment berturut-turut di bawah batas kesulitan
    reason: Mapped[str | None] = mapped_column(String(40))
    mastered_at: Mapped[datetime | None] = moment()
    due_on: Mapped[date | None]        # tenggat menyelesaikan materi lalu mengikuti assessment berikutnya
    first_due_on: Mapped[date | None]  # terisi bila jadwal sudah pernah diganti
    updated_at: Mapped[datetime] = moment(default=now, onupdate=now)


class Decision(Base):
    """ENG-05, NFR-AL-01: setiap keputusan mesin. Hanya bisa ditambah (dijaga trigger database)."""
    __tablename__ = "decisions"
    __table_args__ = (Index("ix_decision_student", "student_id", "at"),)
    id: Mapped[uuid.UUID] = pk()
    at: Mapped[datetime] = moment(default=now)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id"), index=True)
    subcompetency_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("subcompetencies.id"))
    attempt_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("attempts.id"), index=True)
    config_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("config_versions.id"))
    rule: Mapped[str] = mapped_column(String(30))
    reason: Mapped[str] = mapped_column(String(40))
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)
    output: Mapped[dict] = mapped_column(JSONB, default=dict)


class LearningTask(Stamped, Base):
    """LRN-01, NTF-04: materi yang diberikan guru ke satu kelas atau beberapa siswa."""
    __tablename__ = "learning_tasks"
    __table_args__ = (CheckConstraint(one_of("kind", ("task", "recommendation")), name="task_kind"),
                      CheckConstraint(one_of("status", ("active", "cancelled")), name="task_status"),
                      Index("ix_task_class", "class_id", "status"))
    TRACKED = ("status", "due_on", "note")
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = code_column("task_code_seq", "TGS", 6)
    kind: Mapped[str] = mapped_column(String(15), default="task")
    school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id"), index=True)
    teacher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    material_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("materials.id"), index=True)
    class_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("classes.id"))  # kosong = siswa tertentu
    note: Mapped[str | None] = mapped_column(String(500))
    due_on: Mapped[date]
    status: Mapped[str] = mapped_column(String(10), default="active")


# Materi yang sama bisa diberi guru dan juga dipilih mesin; di laporan dihitung satu kali per siswa.
def count_materials():
    return func.count(tuple_(StudyItem.student_id, StudyItem.material_id).distinct())


class StudyItem(Base):
    """Satu materi yang harus dipelajari satu siswa: dari guru (task_id terisi) atau dari mesin adaptif."""
    __tablename__ = "study_items"
    __table_args__ = (CheckConstraint(one_of("status", ("open", "done", "cancelled")), name="study_status"),
                      UniqueConstraint("task_id", "student_id"),
                      Index("uq_engine_item", "student_id", "material_id", unique=True,
                            postgresql_where=text("status = 'open' AND task_id IS NULL")),
                      Index("ix_study_student", "student_id", "status"),
                      Index("ix_study_due", "due_on", postgresql_where=text("status = 'open'")))
    id: Mapped[uuid.UUID] = pk()
    student_id: Mapped[uuid.UUID] = user_fk()
    school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id"), index=True)
    material_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("materials.id"), index=True)
    subcompetency_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("subcompetencies.id"))
    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("learning_tasks.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(10), default="open")
    due_on: Mapped[date]
    first_due_on: Mapped[date | None]  # terisi bila jadwal sudah pernah diganti (hanya boleh 1 kali)
    late: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = moment(default=now)
    opened_at: Mapped[datetime | None] = moment()
    completed_at: Mapped[datetime | None] = moment()


class RubricScore(Base):
    """RUB-02, RUB-03, LRN-05: penilaian satu essay atau rekaman. Penilaian baru menambah baris, tidak menimpa."""
    __tablename__ = "rubric_scores"
    __table_args__ = (CheckConstraint(one_of("method", ("auto", "teacher")), name="rubric_method"),
                      CheckConstraint(one_of("status", ("queued", "proposed", "final", "replaced", "failed")), name="rubric_status"),
                      CheckConstraint("status NOT IN ('proposed','final') OR total IS NOT NULL", name="rubric_total"),
                      Index("uq_rubric_final", "attempt_id", "position", unique=True, postgresql_where=text("status = 'final'")),
                      Index("ix_rubric_answer", "attempt_id", "position"),
                      Index("ix_rubric_queue", "created_at", postgresql_where=text("status = 'queued'")))
    id: Mapped[uuid.UUID] = pk()
    attempt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("attempts.id", ondelete="CASCADE"))
    position: Mapped[int]
    config_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("config_versions.id"))
    method: Mapped[str] = mapped_column(String(10))
    provider: Mapped[str | None] = mapped_column(String(80))  # layanan dan model yang menilai
    scored_by: Mapped[uuid.UUID | None] = person()            # guru yang menilai atau mengesahkan
    dimensions: Mapped[dict] = mapped_column(JSONB, default=dict)  # {dimensi: {score, note}}
    total: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    feedback: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10))
    tries: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[datetime] = moment(default=now)
    finished_at: Mapped[datetime | None] = moment()
    opened_at: Mapped[datetime | None] = moment()  # kapan guru melihat usulan otomatis ini (RUB-04: penilaian buta)


class Message(Base):
    """LRN-06: pesan guru ke siswa. Isinya tidak pernah masuk log."""
    __tablename__ = "messages"
    __table_args__ = (Index("ix_message_inbox", "recipient_id", "created_at"), Index("ix_message_sent", "sender_id", "created_at"))
    id: Mapped[uuid.UUID] = pk()
    batch_id: Mapped[uuid.UUID]  # satu kiriman ke beberapa siswa
    school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id"), index=True)
    sender_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    recipient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = moment(default=now)
    read_at: Mapped[datetime | None] = moment()


class Notification(Base):
    """NTF-02. key mencegah pemberitahuan yang sama terkirim dua kali."""
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("user_id", "key"), Index("ix_notification_user", "user_id", "created_at"))
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    kind: Mapped[str] = mapped_column(String(20))
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    link: Mapped[str | None] = mapped_column(String(120))
    key: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = moment(default=now)
    read_at: Mapped[datetime | None] = moment()


class Delivery(Base):
    """Kiriman email atau WhatsApp dari satu pemberitahuan."""
    __tablename__ = "deliveries"
    __table_args__ = (UniqueConstraint("notification_id", "channel"),
                      CheckConstraint(one_of("channel", ("email", "whatsapp")), name="delivery_channel"),
                      CheckConstraint(one_of("status", ("queued", "sent", "failed")), name="delivery_status"),
                      Index("ix_delivery_queue", "next_at", postgresql_where=text("status = 'queued'")))
    id: Mapped[uuid.UUID] = pk()
    notification_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"))
    channel: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), default="queued")
    tries: Mapped[int] = mapped_column(default=0)
    next_at: Mapped[datetime] = moment(default=now)
    sent_at: Mapped[datetime | None] = moment()
    error: Mapped[str | None] = mapped_column(String(120))


class NotificationPreference(Base):
    """NTF-03: WhatsApp hanya dikirim setelah penerimanya menyetujui."""
    __tablename__ = "notification_preferences"
    user_id: Mapped[uuid.UUID] = user_fk(primary_key=True)
    email: Mapped[bool] = mapped_column(default=True)
    whatsapp: Mapped[bool] = mapped_column(default=False)
    whatsapp_at: Mapped[datetime | None] = moment()
    language: Mapped[str] = mapped_column(String(2), default="id")


class Badge(Base):
    __tablename__ = "badges"
    student_id: Mapped[uuid.UUID] = user_fk(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), primary_key=True)
    earned_at: Mapped[datetime] = moment(default=now)


class StudentExit(Base):
    """HRD-03: kapan siswa keluar. Datanya diarsipkan 5 tahun setelah tanggal ini."""
    __tablename__ = "student_exits"
    student_id: Mapped[uuid.UUID] = user_fk(primary_key=True)
    left_on: Mapped[date]
    archived_at: Mapped[datetime | None] = moment()
    file: Mapped[str | None] = mapped_column(String(160))


class LogArchive(Base):
    """HRD-01: log yang lebih tua dari 5 tahun, dipindah per bulan ke berkas arsip."""
    __tablename__ = "log_archives"
    month: Mapped[date] = mapped_column(primary_key=True)
    rows: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    file: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = moment(default=now)
