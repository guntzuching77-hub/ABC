"""Pekerjaan latar belakang: python -m app.jobs

Tiap menit: kirim antrean email dan WhatsApp, nilai essay dan rekaman, tutup assessment yang waktunya habis.
Sekali sehari: pengingat tenggat, aktivitas turun, dan arsip. Aman dijalankan ulang atau lebih dari satu.
"""
import logging
import sys
import time
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from . import archive, clock, config, scoring
from .db import SessionLocal
from .models import LoginSession, User, UserRole, now
from .models_content import Attempt, Material, MaterialVersion, Subcompetency
from .models_learning import LearnerState, StudyItem
from .notify import deliver, notify, parents, teachers
from .parameters import current

log = logging.getLogger("etale.jobs")
LOCK = 7_340_011  # nomor kunci database: pekerjaan harian hanya berjalan di satu tempat
CLOSED = ("NOT_STARTED", "INITIAL_ASSESSMENT", "MASTERED")


def remind(db: Session):
    """NTF-01, AC-10: H-7, H-3, H-1, dan sehari setelah lewat."""
    today, days = clock.today(), current(db).values["srs"]["reminders"]
    dates = {today + timedelta(days=d): d for d in days} | {today - timedelta(days=1): -1}
    rows = [(i.student_id, f"item:{i.id}:{i.due_on}", title, i.due_on) for i, title in db.execute(
        select(StudyItem, MaterialVersion.title).join(Material, Material.id == StudyItem.material_id)
        .join(MaterialVersion, MaterialVersion.id == Material.live_id).join(User, User.id == StudyItem.student_id)
        .where(StudyItem.status == "open", StudyItem.due_on.in_(dates), User.status == "active"))]
    rows += [(st.student_id, f"map:{st.subcompetency_id}:{st.due_on}", name, st.due_on) for st, name in db.execute(
        select(LearnerState, Subcompetency.name).join(Subcompetency, Subcompetency.id == LearnerState.subcompetency_id)
        .join(User, User.id == LearnerState.student_id)
        .where(LearnerState.due_on.in_(dates), LearnerState.state.not_in((*CLOSED, "LEARNING", "REINFORCEMENT")), User.status == "active"))]
    for student, key, title, due in rows:
        left = dates[due]
        kind = "overdue" if left < 0 else "deadline"
        data = {"title": title, "due": str(due), "days": left}
        notify(db, student, kind, data, key=f"{kind}:{key}:{left}", link="/my-learning")
        if left < 0:
            for parent in parents(db, student):
                notify(db, parent, kind, data, key=f"{kind}:{student}:{key}", link="/children")
    db.commit()


def inactive(db: Session):
    """Aktivitas turun: siswa yang pernah masuk, lalu tidak membuka E-TALE beberapa hari."""
    days = current(db).values["srs"]["inactive_days"]
    last = func.max(LoginSession.last_seen_at)
    rows = db.execute(select(User, UserRole.school_id, last).join(UserRole, UserRole.user_id == User.id)
                      .join(LoginSession, LoginSession.user_id == User.id).where(UserRole.role == "student", User.status == "active")
                      .group_by(User.id, UserRole.school_id).having(last < now() - timedelta(days=days))).all()
    for user, school_id, seen in rows:
        data = {"student": user.name, "days": days}
        targets = [(user.id, "/my-learning")] + [(p, "/children") for p in parents(db, user.id)]
        targets += [(t, "/teaching") for t in teachers(db, user.id, school_id)]
        for target, link in targets:
            notify(db, target, "inactive", data, key=f"inactive:{user.id}:{clock.day(seen)}", link=link)
    db.commit()


def close_expired(db: Session):
    """Assessment yang ditinggal tetap berakhir walaupun siswa tidak pernah kembali."""
    from .routers.attempts import settle
    deadline = Attempt.sections[0]["deadline"].astext
    ids = db.scalars(select(Attempt.id).where(Attempt.status == "in_progress", deadline < now().isoformat())).all()
    for i in ids:
        settle(db, db.get(Attempt, i, with_for_update=True))
        db.commit()


def daily(db: Session):
    if not db.scalar(text("SELECT pg_try_advisory_xact_lock(:n)"), {"n": LOCK}):
        return
    remind(db)
    inactive(db)
    archive.note_exits(db)
    log.info("arsip: %s baris log, %s siswa", archive.archive_logs(db), archive.archive_students(db))


def run(task) -> bool:
    try:
        with SessionLocal() as db:
            task(db)
        return True
    except Exception:
        log.exception("pekerjaan %s gagal", task.__name__)
        return False


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    once, done_on = "--once" in sys.argv, None
    while True:
        results = [run(t) for t in (deliver, scoring.run, close_expired)]
        if done_on != clock.today() and run(daily):
            done_on = clock.today()
        if all(results):  # dibaca pemeriksaan kesehatan di docker compose
            Path(config.JOBS_BEAT).write_text(now().isoformat())
        if once:
            return
        time.sleep(60)


if __name__ == "__main__":
    main()
