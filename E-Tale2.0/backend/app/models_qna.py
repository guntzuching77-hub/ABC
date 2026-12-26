"""Tabel menu Tanya Jawab (Q&A): pertanyaan umum per role, dan pertanyaan yang dikirim pengguna."""
import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base
from .models import Stamped, now, pk, user_fk
from .models_billing import moment


class Faq(Stamped, Base):
    """Pertanyaan umum. roles kosong = untuk semua role. Teks Inggris boleh kosong; layar memakai teks Indonesia."""
    __tablename__ = "faqs"
    TRACKED = ("question_id", "question_en", "answer_id", "answer_en", "roles", "position", "published")
    id: Mapped[uuid.UUID] = pk()
    roles: Mapped[list] = mapped_column(JSONB, default=list, server_default=text("'[]'"))
    question_id: Mapped[str] = mapped_column(String(300))
    question_en: Mapped[str | None] = mapped_column(String(300))
    answer_id: Mapped[str] = mapped_column(Text)
    answer_en: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(default=100, server_default=text("100"))
    published: Mapped[bool] = mapped_column(default=True, server_default=text("true"))


class HelpQuestion(Base):
    """Pertanyaan dari satu pengguna. Hanya penanya dan Super Admin yang bisa membacanya."""
    __tablename__ = "help_questions"
    __table_args__ = (Index("ix_help_waiting", "created_at", postgresql_where=text("answered_at IS NULL")),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = user_fk(index=True)
    school_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("schools.id", ondelete="SET NULL"))
    role: Mapped[str] = mapped_column(String(20))
    question: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = moment(default=now)
    answer: Mapped[str | None] = mapped_column(Text)
    answered_at: Mapped[datetime | None] = moment()
    answered_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
