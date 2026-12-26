"""RUB-02, RUB-03: antrean penilaian essay dan rekaman.

Layanan luar hanya menerima soal, rubric, dan jawaban: tanpa nama, sekolah, atau kode siswa. Jawaban hanya dikirim bila
orang tua menyetujui penyimpanan data anaknya. Bila gagal, nilainya tetap kosong (Evidence Pending) dan guru menilainya.
"""
import logging
import tempfile
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .adaptive.params import total
from .models import ClassStudent, Consent, SchoolClass, User, now
from .models_content import Answer, Attempt, Media
from .models_learning import ConfigVersion, RubricScore
from .notify import notify, teachers
from .parameters import current

RUBRIC_OF = {"essay": "writing", "recording": "speaking"}
MAX_TRIES = 3
AUTO_FROM = 2  # versi teks persetujuan pertama yang menyebut penilaian otomatis
log = logging.getLogger(__name__)


def ready(kind: str) -> bool:
    """Apakah layanan penilaian untuk jenis soal ini sudah dipasang."""
    writing = config.WRITING_PROVIDER == "claude"
    return writing if kind == "essay" else writing and config.SPEAKING_PROVIDER == "azure" and bool(config.AZURE_SPEECH_KEY)


def allowed(db: Session, attempt: Attempt, minimum: int) -> bool:
    """Persetujuan dengan teks lama belum menyebut penilaian otomatis, jadi belum cukup."""
    consent = db.scalar(select(Consent).where(Consent.student_id == attempt.student_id).order_by(Consent.at.desc()).limit(1))
    grade = db.scalar(select(SchoolClass.grade).join(ClassStudent, ClassStudent.class_id == SchoolClass.id).where(
        ClassStudent.user_id == attempt.student_id, ClassStudent.ended_at.is_(None), SchoolClass.school_id == attempt.school_id).limit(1))
    return bool(consent and consent.granted and consent.version >= AUTO_FROM) and grade is not None and grade >= minimum


def request(db: Session, attempt: Attempt):
    """Masukkan jawaban yang menunggu penilaian ke antrean, atau beri tahu guru."""
    db.flush()
    waiting = [a for a in db.scalars(select(Answer).where(Answer.attempt_id == attempt.id)) if a.score is None]
    if not waiting or attempt.status != "submitted":
        return
    auto = allowed(db, attempt, current(db).values["scoring"]["min_grade"])
    asked = set(db.scalars(select(RubricScore.position).where(RubricScore.attempt_id == attempt.id)))
    for a in waiting:
        kind = a.snapshot["kind"]
        if auto and ready(kind) and a.position not in asked:
            db.add(RubricScore(attempt_id=attempt.id, position=a.position, config_id=current(db, RUBRIC_OF[kind]).id,
                               method="auto", status="queued"))
    tell_teachers(db, attempt)


def tell_teachers(db: Session, attempt: Attempt):
    for teacher in teachers(db, attempt.student_id, attempt.school_id):
        notify(db, teacher, "to_review", {}, key=f"to_review:{attempt.id}", link="/reviews")


def latest(db: Session, attempt_id: uuid.UUID) -> dict[int, RubricScore]:
    """Nilai yang sah per jawaban; bila belum ada, usulan atau antrean terakhir."""
    order = {"final": 3, "proposed": 2, "queued": 1, "failed": 1, "replaced": 0}
    rows = db.scalars(select(RubricScore).where(RubricScore.attempt_id == attempt_id).order_by(RubricScore.created_at))
    return {r.position: r for r in sorted(rows, key=lambda r: order[r.status])}


def rubric_json(db: Session, row: RubricScore | None, *, staff: bool) -> dict | None:
    """AC-14, AC-18. Siswa hanya melihat nilai yang sudah sah."""
    if not row or (not staff and row.status != "final"):
        return None
    version = db.get(ConfigVersion, row.config_id)
    judge = db.get(User, row.scored_by) if row.scored_by else None
    values = version.values
    return {"id": str(row.id), "status": row.status, "method": row.method, "provider": row.provider,
            "scored_by": judge.name if judge else None, "version": version.number, "is_draft": version.approved_at is None,
            "total": row.total, "feedback": row.feedback, "at": row.finished_at or row.created_at, "error": row.error if staff else None,
            "dimensions": [{**d, **row.dimensions[d["key"]], "descriptor": values["descriptors"][str(row.dimensions[d["key"]]["score"])]}
                           for d in values["dimensions"] if d["key"] in row.dimensions]}


def finalize(db: Session, row: RubricScore):
    """Jadikan nilai yang sah; nilai sah sebelumnya tetap tersimpan sebagai riwayat."""
    for old in db.scalars(select(RubricScore).where(RubricScore.attempt_id == row.attempt_id, RubricScore.position == row.position,
                                                    RubricScore.id != row.id, RubricScore.status == "final")):
        old.status = "replaced"
    db.flush()
    row.status = "final"
    db.flush()
    from .routers.attempts import finished, score
    attempt = db.get(Attempt, row.attempt_id, with_for_update=True)
    score(db, attempt)
    finished(db, attempt)


def judge(answer: Answer, rubric: dict, media: Media | None) -> tuple[str, dict, str]:
    """(layanan, {dimensi: {score, note}}, masukan). Galat apa pun berarti belum dinilai."""
    from . import providers
    if answer.snapshot["kind"] == "essay":
        return providers.writing(answer.snapshot, answer.response["text"], rubric)
    from .routers.media import key
    from .storage import storage
    with tempfile.TemporaryDirectory(prefix="etale-score-") as folder:
        path = Path(folder) / "voice"
        storage.fetch(key(media), path)
        return providers.speaking(answer.snapshot, path, rubric)


def run(db: Session, limit: int = 20) -> dict:
    """Dipanggil app.jobs. Satu jawaban per transaksi; layanan dipanggil tanpa menahan kunci database."""
    count, seen = {"scored": 0, "failed": 0}, []  # yang gagal dicoba lagi pada putaran berikutnya, bukan saat itu juga
    for _ in range(limit):
        row = db.scalar(select(RubricScore).where(RubricScore.status == "queued", RubricScore.id.not_in(seen)).order_by(RubricScore.tries, RubricScore.created_at)
                        .limit(1).with_for_update(skip_locked=True))
        if not row:
            break
        row.tries += 1
        row_id, tries = row.id, row.tries
        seen.append(row_id)
        answer = db.get(Answer, (row.attempt_id, row.position))
        rubric = db.get(ConfigVersion, row.config_id).values
        media = db.get(Media, uuid.UUID(answer.response["media_id"])) if answer.snapshot["kind"] == "recording" else None
        db.commit()
        error = None
        try:
            provider, dimensions, feedback = judge(answer, rubric, media)
        except Exception as problem:  # layanan luar: jangan sampai satu jawaban menghentikan antrean
            log.warning("penilaian %s gagal: %s", row_id, type(problem).__name__)
            error = type(problem).__name__[:60]
        row = db.get(RubricScore, row_id, with_for_update=True, populate_existing=True)
        if row.status != "queued":
            db.commit()
            continue
        if error:
            row.error = error
            if tries >= MAX_TRIES:
                row.status, row.finished_at = "failed", now()
                count["failed"] += 1
        else:
            row.provider, row.dimensions, row.feedback, row.error = provider, dimensions, feedback, None
            row.total, row.finished_at = total(rubric, dimensions), now()
            confirmed = db.scalar(select(RubricScore.id).where(RubricScore.attempt_id == row.attempt_id,
                                                               RubricScore.position == row.position, RubricScore.status == "final"))
            row.status = "proposed"
            if not confirmed and not current(db).values["scoring"]["teacher_confirms"]:
                finalize(db, row)
            count["scored"] += 1
        db.commit()
    return count
