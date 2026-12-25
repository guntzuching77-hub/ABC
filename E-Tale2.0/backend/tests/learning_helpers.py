"""Langkah yang berulang di tes Sprint 11 sampai 17."""
import uuid
from datetime import timedelta

from sqlalchemy import select, update

from app.db import SessionLocal
from app.models import AuditLog, now
from app.models_content import Answer, Attempt, Material, MaterialVersion, Objective, Question, Subcompetency
from app.models_learning import Decision, LearnerState, Notification, StudyItem

from .content_helpers import objective, ok, published
from .test_rbac import send, signin
from .test_sprint10 import DATA, right


def material(client, tag, title="Materi Uji"):
    """Materi standar platform: boleh dipakai semua sekolah. client harus Super Admin."""
    return published(client, tag, title, is_standard=True)


def bank(tag, count=20, kind="true_false", levels=range(1, 11)):
    """Soal terbit langsung di database, tersebar di semua level."""
    from app import grading
    levels = list(levels)
    with SessionLocal() as db:
        db.add_all(Question(kind=kind, objective_id=uuid.UUID(tag), difficulty=levels[n % len(levels)], prompt=f"Soal {n} ___" if kind == "fill" else f"Soal {n}",
                            data=grading.clean(kind, *DATA[kind]), status="published") for n in range(count))
        db.commit()


def sub_of(tag) -> str:
    with SessionLocal() as db:
        return str(db.get(Objective, uuid.UUID(tag)).subcompetency_id)


def state(student_id, sub) -> LearnerState | None:
    with SessionLocal() as db:
        return db.get(LearnerState, (student_id, uuid.UUID(sub)))


def put_state(student_id, sub, name, level=5, **extra):
    """Letakkan siswa di satu status tanpa menjalani semua langkahnya."""
    with SessionLocal() as db:
        row = db.get(LearnerState, (student_id, uuid.UUID(sub))) or LearnerState(student_id=student_id, subcompetency_id=uuid.UUID(sub))
        row.state, row.level, row.level_since = name, level, now() - timedelta(days=30)
        row.evidence, row.failures = {}, 0
        for key, value in extra.items():
            setattr(row, key, value)
        db.add(row)
        db.commit()


def decisions(student_id, *rules):
    with SessionLocal() as db:
        rows = db.scalars(select(Decision).where(Decision.student_id == student_id).order_by(Decision.at)).all()
        return [d for d in rows if not rules or d.rule in rules]


def notes(user_id, kind=None):
    with SessionLocal() as db:
        rows = db.scalars(select(Notification).where(Notification.user_id == user_id).order_by(Notification.created_at)).all()
        return [n for n in rows if not kind or n.kind == kind]


def logged(action, actor, result="ok"):
    """Log tidak pernah dikosongkan di antara tes, jadi selalu dicari per pelaku."""
    with SessionLocal() as db:
        return list(db.scalars(select(AuditLog).where(AuditLog.action == action, AuditLog.result == result, AuditLog.actor_id == actor)))


def wrong(snap):
    return {"true_false": {"value": not snap["data"].get("correct")}, "multiple_choice": {"choice": None}, "essay": {"text": " "}}[snap["kind"]]


def run(student, mode, skill="reading", sub=None, correct=lambda n: True, stop=None):
    """Kerjakan satu sesi adaptif. correct(n): jawaban ke-n benar atau salah."""
    view = ok(send(student, "POST", "/adaptive", {"mode": mode, "skill": skill, "subcompetency_id": sub}))
    n = 0
    while view["status"] == "in_progress":
        if stop is not None and n >= stop:
            return ok(send(student, "POST", f"/adaptive/{view['id']}/finish"))
        place = view["question"]["position"]
        with SessionLocal() as db:
            a = db.get(Answer, (uuid.UUID(view["id"]), place))
            response = right(a) if correct(n) else wrong(a.snapshot)
        view = ok(send(student, "POST", f"/adaptive/{view['id']}/answer", {"position": place, "response": response}))
        n += 1
        assert n < 60
    return view


def due(student_id, days, first=None):
    """Geser semua tenggat siswa ini ke sekian hari dari sekarang."""
    from app import clock
    day = clock.today() + timedelta(days=days)
    with SessionLocal() as db:
        db.execute(update(StudyItem).where(StudyItem.student_id == student_id).values(due_on=day))
        db.execute(update(LearnerState).where(LearnerState.student_id == student_id).values(due_on=day))
        db.commit()
