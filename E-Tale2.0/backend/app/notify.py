"""NTF-02, NTF-03: pemberitahuan di aplikasi, email, dan WhatsApp.

Fitur lain cukup memanggil notify(). Email dan WhatsApp masuk antrean dan dikirim oleh app.jobs, supaya layanan luar
yang lambat tidak menahan halaman.
"""
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from . import config
from .models import ClassTeacher, ClassStudent, Consent, ParentChild, SchoolClass, User, now
from .models_learning import Delivery, Notification, NotificationPreference

FICTIONAL = "@siswa.etale.invalid"
MAX_TRIES = 5

# kind: (judul id, isi id, judul en, isi en). {x} diisi dari data.
TEXTS = {
    "task": ("Tugas baru", "{teacher} memberi materi \"{title}\". Tenggat {due}.",
             "New task", "{teacher} assigned \"{title}\". Due {due}."),
    "recommendation": ("Rekomendasi materi", "Materi \"{title}\" disarankan untuk dipelajari. Tenggat {due}.",
                       "Recommended material", "\"{title}\" is recommended for you. Due {due}."),
    "deadline": ("Tenggat mendekat", "\"{title}\" jatuh tempo {due} ({days} hari lagi).",
                 "Deadline approaching", "\"{title}\" is due {due} ({days} days left)."),
    "overdue": ("Tenggat terlewat", "\"{title}\" melewati tenggat {due}. Masih bisa dikerjakan dan dicatat terlambat.",
                "Deadline passed", "\"{title}\" passed its due date {due}. It can still be done and is recorded as late."),
    "result": ("Hasil assessment", "Hasil \"{title}\" sudah tersedia.", "Assessment result", "The result of \"{title}\" is ready."),
    "mastered": ("Subkompetensi dikuasai", "\"{title}\" sudah dikuasai.", "Skill mastered", "\"{title}\" has been mastered."),
    "message": ("Pesan dari guru", "{teacher} mengirim pesan. Buka E-TALE untuk membacanya.",
                "Message from your teacher", "{teacher} sent a message. Open E-TALE to read it."),
    "inactive": ("Aktivitas belajar turun", "{student} tidak membuka E-TALE selama {days} hari.",
                 "Learning activity dropped", "{student} has not opened E-TALE for {days} days."),
    "to_review": ("Jawaban menunggu penilaian", "Ada jawaban speaking atau writing yang menunggu penilaian guru.",
                  "Answers waiting for review", "Speaking or writing answers are waiting for a teacher's review."),
    "asked": ("Pertanyaan baru", "Ada pertanyaan pengguna yang menunggu jawaban di menu Tanya Jawab.",
              "New question", "A user's question is waiting for an answer in the Q&A menu."),
    "answered": ("Pertanyaanmu sudah dijawab", "Buka menu Tanya Jawab di E-TALE untuk membaca jawabannya.",
                 "Your question was answered", "Open the Q&A menu in E-TALE to read the answer."),
}


def text(kind: str, data: dict, language: str = "id") -> tuple[str, str]:
    parts = TEXTS[kind]
    title, body = parts[:2] if language == "id" else parts[2:]
    return title, body.format(**data)


def whatsapp_allowed(db: Session, user: User) -> bool:
    """Siswa juga memerlukan persetujuan orang tua."""
    if not user.has_role("student"):
        return True
    return bool(db.scalar(select(Consent.granted).where(Consent.student_id == user.id).order_by(Consent.at.desc()).limit(1)))


def notify(db: Session, user_id: UUID, kind: str, data: dict, *, key: str, link: str | None = None):
    """Aman dipanggil berulang: key yang sama hanya menghasilkan satu pemberitahuan."""
    new = db.scalar(insert(Notification).values(user_id=user_id, kind=kind, data=data, key=key[:160], link=link)
                    .on_conflict_do_nothing().returning(Notification.id))
    if not new:
        return
    user, choice = db.get(User, user_id), db.get(NotificationPreference, user_id)
    if user.email and not user.email.endswith(FICTIONAL) and (not choice or choice.email):
        db.add(Delivery(notification_id=new, channel="email"))
    if user.phone and choice and choice.whatsapp and config.WHATSAPP_READY and whatsapp_allowed(db, user):
        db.add(Delivery(notification_id=new, channel="whatsapp"))


def parents(db: Session, student_id: UUID) -> list[UUID]:
    return list(db.scalars(select(ParentChild.parent_id).join(User, User.id == ParentChild.parent_id)
                           .where(ParentChild.student_id == student_id, User.status == "active")))


def teachers(db: Session, student_id: UUID, school_id: UUID) -> list[UUID]:
    return list(db.scalars(select(ClassTeacher.user_id).distinct()
                           .join(ClassStudent, ClassStudent.class_id == ClassTeacher.class_id)
                           .join(SchoolClass, SchoolClass.id == ClassTeacher.class_id)
                           .where(ClassStudent.user_id == student_id, ClassStudent.ended_at.is_(None),
                                  ClassTeacher.ended_at.is_(None), SchoolClass.school_id == school_id)))


def deliver(db: Session, limit: int = 100) -> dict:
    """Kirim antrean. Gagal: dicoba lagi makin jarang, lalu berhenti setelah MAX_TRIES."""
    from . import mailer, whatsapp
    count = {"sent": 0, "failed": 0}
    for _ in range(limit):
        row = db.scalar(select(Delivery).where(Delivery.status == "queued", Delivery.next_at <= now())
                        .order_by(Delivery.next_at).limit(1).with_for_update(skip_locked=True))
        if not row:
            break
        note = db.get(Notification, row.notification_id)
        user, choice = db.get(User, note.user_id), db.get(NotificationPreference, note.user_id)
        title, body = text(note.kind, note.data, choice.language if choice else "id")
        address = user.email if row.channel == "email" else user.phone
        row.tries += 1
        try:
            if not address or user.status != "active" or (row.channel == "whatsapp" and not (choice and choice.whatsapp)):
                row.status, row.error = "failed", "recipient_unavailable"
            elif row.channel == "email":
                mailer.send(address, f"E-TALE: {title}", f"{body}\n\n{config.FRONTEND_URL}{note.link or ''}\n")
                row.status = "sent"
            else:
                whatsapp.send(address, title, body, choice.language)
                row.status = "sent"
        except Exception as error:  # layanan luar: apa pun penyebabnya, antrean lain tetap jalan
            row.error = f"{type(error).__name__}"[:120]
            row.next_at = now() + timedelta(minutes=5 * 3 ** row.tries)
            if row.tries >= MAX_TRIES:
                row.status = "failed"
        if row.status == "sent":
            row.sent_at, row.error = now(), None
        if row.status != "queued":
            count[row.status] += 1
        db.commit()
    return count
