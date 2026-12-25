"""HRD-01, HRD-03: arsip setelah 5 tahun.

Log yang lebih tua dari 5 tahun dipindah per bulan ke berkas terkompresi. Data siswa yang keluar 5 tahun lalu disalin ke
berkas arsip; data aslinya TIDAK dihapus otomatis, karena penghapusan permanen menunggu kebijakan pemilik produk.
"""
import gzip
import hashlib
import json
import tempfile
import uuid
from datetime import date, datetime, time
from pathlib import Path

from sqlalchemy import delete, func, inspect, select, text
from sqlalchemy.orm import Session

from . import clock
from .models import AuditLog, ClassStudent, Consent, ParentChild, StudentProfile, User, UserRole, now
from .models_content import Answer, Attempt, Media
from .models_learning import Badge, Decision, LearnerProfile, LearnerState, LogArchive, Message, RubricScore, StudentExit, StudyItem
from .storage import storage

YEARS = 5


def years_ago(value: date, years: int = YEARS) -> date:
    try:
        return value.replace(year=value.year - years)
    except ValueError:  # 29 Februari
        return value.replace(year=value.year - years, day=28)


def plain(row, skip=()) -> dict:
    return {c.key: getattr(row, c.key) for c in inspect(type(row)).column_attrs if c.key not in skip}


def save(key: str, lines) -> tuple[str, int]:
    """Tulis JSON per baris, lalu baca kembali dari penyimpanan untuk memastikan isinya utuh."""
    with tempfile.TemporaryDirectory(prefix="etale-archive-") as folder:
        path, count = Path(folder) / "out.gz", 0
        with gzip.open(path, "wt", encoding="utf-8") as f:
            for line in lines:
                f.write(json.dumps(line, default=str, ensure_ascii=False) + "\n")
                count += 1
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        storage.put(key, path, "application/gzip")
        copy = Path(folder) / "copy.gz"
        storage.fetch(key, copy)
        if hashlib.sha256(copy.read_bytes()).hexdigest() != digest:
            raise RuntimeError("arsip rusak")
    return digest, count


def archive_logs(db: Session) -> int:
    """Pindahkan bulan-bulan yang seluruhnya lebih tua dari 5 tahun. Trigger database menolak penghapusan yang lebih baru."""
    limit = clock.month_start(years_ago(clock.today()))
    oldest = db.scalar(select(func.min(AuditLog.time)))
    moved = 0
    while oldest and clock.day(oldest) < limit:
        month = clock.month_start(clock.day(oldest))
        start, end = (datetime.combine(d, time.min, clock.WIB) for d in (month, clock.add_months(month, 1)))
        where = (AuditLog.time >= start, AuditLog.time < end)
        key = f"archive/logs/{month:%Y-%m}-{uuid.uuid4().hex[:8]}.jsonl.gz"
        digest, count = save(key, (plain(r) for r in db.scalars(select(AuditLog).where(*where).order_by(AuditLog.time))))
        db.execute(text("SELECT set_config('etale.archive', 'on', true)"))
        gone = db.execute(delete(AuditLog).where(*where)).rowcount
        if gone != count:
            db.rollback()
            raise RuntimeError("jumlah log berubah saat diarsipkan")
        db.add(LogArchive(month=month, rows=count, sha256=digest, file=key))
        db.commit()
        moved += count
        oldest = db.scalar(select(func.min(AuditLog.time)))
    return moved


def note_exits(db: Session):
    """Catat siswa yang sudah tidak punya sekolah atau dinonaktifkan; siswa yang kembali dicoret dari daftar."""
    active = select(UserRole.user_id).join(User, User.id == UserRole.user_id).where(UserRole.role == "student", User.status == "active")
    db.execute(delete(StudentExit).where(StudentExit.archived_at.is_(None), StudentExit.student_id.in_(active)))
    known = select(StudentExit.student_id)
    studied = select(ClassStudent.user_id).union(select(UserRole.user_id).where(UserRole.role == "student"))
    for user in db.scalars(select(User).where(User.id.in_(studied), User.id.not_in(active), User.id.not_in(known))):
        ended = db.scalar(select(func.max(ClassStudent.ended_at)).where(ClassStudent.user_id == user.id))
        db.add(StudentExit(student_id=user.id, left_on=clock.day(max(filter(None, (ended, user.updated_at))))))
    db.commit()


def student_lines(db: Session, user: User):
    yield {"table": "users", **plain(user, ("password_hash", "failed_count", "locked_until"))}
    attempts = select(Attempt.id).where(Attempt.student_id == user.id)
    for table, where in ((StudentProfile, StudentProfile.user_id == user.id), (ClassStudent, ClassStudent.user_id == user.id),
                         (ParentChild, ParentChild.student_id == user.id), (Consent, Consent.student_id == user.id),
                         (Attempt, Attempt.student_id == user.id), (Answer, Answer.attempt_id.in_(attempts)),
                         (Media, Media.attempt_id.in_(attempts)), (RubricScore, RubricScore.attempt_id.in_(attempts)),
                         (StudyItem, StudyItem.student_id == user.id), (LearnerProfile, LearnerProfile.student_id == user.id),
                         (LearnerState, LearnerState.student_id == user.id), (Decision, Decision.student_id == user.id),
                         (Message, Message.recipient_id == user.id), (Badge, Badge.student_id == user.id)):
        for row in db.scalars(select(table).where(where)):
            yield {"table": table.__tablename__, **plain(row, ("certificate",))}


def archive_students(db: Session) -> int:
    done = 0
    for row in list(db.scalars(select(StudentExit).where(StudentExit.archived_at.is_(None), StudentExit.left_on <= years_ago(clock.today())).limit(50))):
        row.file = f"archive/students/{row.student_id}.jsonl.gz"
        save(row.file, student_lines(db, db.get(User, row.student_id)))
        row.archived_at = now()
        db.commit()
        done += 1
    return done
