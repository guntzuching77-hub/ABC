"""LRN-01, LRN-04, LRN-06, NTF-04: guru memberi materi, memantau, dan mengirim pesan ke siswa yang ditugaskan."""
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import clock
from ..content import library, student_materials
from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import ClassStudent, ClassTeacher, LoginSession, SchoolClass, User, now
from ..models_billing import SKILLS
from ..models_content import Attempt, Material, MaterialVersion, Objective
from ..models_learning import LearnerState, LearningTask, Message, RubricScore, StudyItem, count_materials
from ..notify import notify
from ..parameters import current
from ..rbac import Ctx, assigned_students, context, deny
from ..reports import skill_averages
from ..schemas_learning import NewMessage, NewTask
from .assessments import taught, visible_classes
from .common import org_names

router = APIRouter(tags=["teaching"])
SAVE = [Depends(require_csrf)]


def recipients(db: Session, request: Request, ctx: Ctx, class_id, student_ids, action: str) -> list[uuid.UUID]:
    """Siswa aktif yang ditugaskan ke guru ini: satu kelas, atau yang dipilih. Selain itu ditolak."""
    if not ctx.has("teacher"):
        deny(db, request, ctx, action)
    if class_id:
        if class_id not in taught(db, ctx):
            deny(db, request, ctx, action, target=class_id)
        found = db.scalars(select(ClassStudent.user_id).join(User, User.id == ClassStudent.user_id).where(
            ClassStudent.class_id == class_id, ClassStudent.ended_at.is_(None), User.status == "active"))
        return list(found)
    wanted = set(student_ids)
    mine = set(db.scalars(select(User.id).where(User.id.in_(assigned_students(ctx.user.id, ctx.school_id)), User.status == "active")))
    if not wanted <= mine:
        deny(db, request, ctx, action, target=next(iter(wanted - mine)))
    return list(wanted)


def give(db: Session, task: LearningTask, students: list[uuid.UUID]):
    material = db.get(Material, task.material_id)
    sub = db.get(Objective, material.live.objective_id).subcompetency_id
    db.add_all(StudyItem(student_id=i, school_id=task.school_id, material_id=task.material_id, subcompetency_id=sub, task_id=task.id,
                         due_on=task.due_on) for i in students)
    db.flush()
    teacher = db.get(User, task.teacher_id).name
    for i in students:
        notify(db, i, task.kind, {"teacher": teacher, "title": material.live.title, "due": str(task.due_on)}, key=f"task:{task.id}",
               link="/my-learning")


def tasks_json(db: Session, ctx: Ctx, rows: list[LearningTask]) -> list[dict]:
    ids = [r.id for r in rows]
    counts = {i: (total, done, late) for i, total, done, late in db.execute(
        select(StudyItem.task_id, func.count(), func.count().filter(StudyItem.status == "done"),
               func.count().filter(StudyItem.late | ((StudyItem.status == "open") & (StudyItem.due_on < clock.today()))))
        .where(StudyItem.task_id.in_(ids)).group_by(StudyItem.task_id))}
    titles = dict(db.execute(select(Material.id, MaterialVersion.title).join(MaterialVersion, MaterialVersion.id == Material.live_id)
                             .where(Material.id.in_({r.material_id for r in rows}))).all())
    rooms, teachers = org_names(db, SchoolClass, [r.class_id for r in rows]), org_names(db, User, [r.teacher_id for r in rows])
    result = []
    for r in rows:
        total, done, late = counts.get(r.id, (0, 0, 0))
        result.append({"id": str(r.id), "code": r.code, "kind": r.kind, "name": titles.get(r.material_id, "–"),
                       "material_id": str(r.material_id), "class": rooms.get(r.class_id), "teacher": teachers.get(r.teacher_id),
                       "note": r.note, "due_on": r.due_on, "status": r.status, "students": total, "done": done, "late": late,
                       "created_at": r.created_at, "can_cancel": r.status == "active" and r.teacher_id == ctx.user.id})
    return result


@router.get("/tasks")
def list_tasks(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    query = select(LearningTask).where(LearningTask.school_id == ctx.school_id)
    if not (ctx.has("principal") or ctx.has("school_admin")):
        if not ctx.has("teacher"):
            deny(db, request, ctx, "list_tasks")
        query = query.where(LearningTask.teacher_id == ctx.user.id)
    return tasks_json(db, ctx, list(db.scalars(query.order_by(LearningTask.created_at.desc()).limit(500))))


@router.post("/tasks", status_code=201, dependencies=SAVE)
def create_task(data: NewTask, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    students = recipients(db, request, ctx, data.class_id, data.student_ids, "create_task")
    if data.material_id not in library(db, ctx):
        deny(db, request, ctx, "create_task", target=data.material_id)
    if not students:
        fail(409, "no_students")
    if any(data.material_id not in student_materials(db, i, ctx.school_id) for i in students):  # AC-17
        fail(409, "not_licensed_for_student")
    today = clock.today()
    due = data.due_on or today + timedelta(days=current(db).values["srs"]["deadline_days"])
    if not today <= due <= today + timedelta(days=366):
        fail(422, "bad_due_date")
    task = LearningTask(kind=data.kind, school_id=ctx.school_id, teacher_id=ctx.user.id, material_id=data.material_id,
                        class_id=data.class_id, note=data.note, due_on=due)
    db.add(task)
    db.flush()
    give(db, task, students)
    audit(db, request, f"create_{data.kind}", actor=ctx.user.id, target=data.material_id if data.class_id or len(students) > 1 else students[0],
          school=ctx.school_id, detail={"after": {"code": task.code, "students": len(students), "due_on": str(due),
                                                  **({"note": data.note} if data.kind == "recommendation" else {})}})
    db.commit()
    return tasks_json(db, ctx, [task])[0]


def one_task(db: Session, request: Request, ctx: Ctx, task_id: uuid.UUID, action: str) -> LearningTask:
    row = db.get(LearningTask, task_id, with_for_update=True)
    watcher = ctx.has("principal") or ctx.has("school_admin")
    if not row or row.school_id != ctx.school_id or not (row.teacher_id == ctx.user.id and ctx.has("teacher") or
                                                         watcher and action == "read_task"):
        deny(db, request, ctx, action, target=task_id)
    return row


@router.get("/tasks/{task_id}")
def read_task(task_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = one_task(db, request, ctx, task_id, "read_task")
    today = clock.today()
    rows = db.execute(select(StudyItem, User.name).join(User, User.id == StudyItem.student_id).where(StudyItem.task_id == row.id)
                      .order_by(User.name))
    return {**tasks_json(db, ctx, [row])[0], "items": [
        {"id": str(i.id), "student_id": str(i.student_id), "student": name, "status": i.status, "opened_at": i.opened_at,
         "completed_at": i.completed_at, "due_on": i.due_on, "rescheduled": i.first_due_on is not None,
         "late": i.late or (i.status == "open" and i.due_on < today)} for i, name in rows]}


@router.post("/tasks/{task_id}/cancel", dependencies=SAVE)
def cancel_task(task_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Yang sudah selesai tetap menjadi riwayat."""
    row = one_task(db, request, ctx, task_id, "cancel_task")
    if row.status != "active":
        fail(409, "wrong_status")
    row.status = "cancelled"
    for item in db.scalars(select(StudyItem).where(StudyItem.task_id == row.id, StudyItem.status == "open")):
        item.status = "cancelled"
    audit(db, request, "cancel_task", actor=ctx.user.id, target=row.material_id, school=row.school_id,
          detail={"before": {"status": "active"}, "after": {"code": row.code, "status": "cancelled"}})
    db.commit()
    return tasks_json(db, ctx, [row])[0]


# --- Pesan (LRN-06) ---
@router.post("/messages", status_code=201, dependencies=SAVE)
def send_message(data: NewMessage, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    students = recipients(db, request, ctx, data.class_id, data.student_ids, "send_message")
    if not students:
        fail(409, "no_students")
    batch = uuid.uuid4()
    db.add_all(Message(batch_id=batch, school_id=ctx.school_id, sender_id=ctx.user.id, recipient_id=i, body=data.body) for i in students)
    for i in students:
        notify(db, i, "message", {"teacher": ctx.user.name}, key=f"message:{batch}", link="/messages")
    audit(db, request, "send_message", actor=ctx.user.id, target=students[0] if len(students) == 1 else data.class_id,
          school=ctx.school_id, detail={"after": {"students": len(students)}})  # isi pesan tidak masuk log
    db.commit()
    return {"students": len(students)}


@router.get("/messages")
def list_messages(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Siswa melihat yang diterimanya; guru melihat yang dikirimnya."""
    if ctx.has("teacher"):
        rows = db.execute(select(Message.batch_id, func.min(Message.body), func.min(Message.created_at), func.count(),
                                 func.count(Message.read_at), func.min(User.name)).join(User, User.id == Message.recipient_id)
                          .where(Message.sender_id == ctx.user.id, Message.school_id == ctx.school_id).group_by(Message.batch_id)
                          .order_by(func.min(Message.created_at).desc()).limit(200))
        return [{"id": str(i), "body": body, "at": at, "students": n, "read": read, "to": name if n == 1 else None}
                for i, body, at, n, read, name in rows]
    if not ctx.has("student"):
        deny(db, request, ctx, "list_messages")
    rows = db.execute(select(Message, User.name).join(User, User.id == Message.sender_id).where(Message.recipient_id == ctx.user.id)
                      .order_by(Message.created_at.desc()).limit(200))
    return [{"id": str(m.id), "body": m.body, "at": m.created_at, "from": name, "read_at": m.read_at} for m, name in rows]


@router.post("/messages/{message_id}/read", dependencies=SAVE)
def read_message(message_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = db.get(Message, message_id)
    if not row or row.recipient_id != ctx.user.id:
        deny(db, request, ctx, "read_message", target=message_id)
    row.read_at = row.read_at or now()
    db.commit()
    return {"ok": True}


# --- Pantauan guru (LRN-04) ---
def learners(db: Session, ids: set[uuid.UUID]) -> list[dict]:
    """Ringkasan per siswa: nilai per skill, materi, dan kapan terakhir aktif."""
    today = clock.today()
    study = {i: (o, d, late) for i, o, d, late in db.execute(
        select(StudyItem.student_id, count_materials().filter(StudyItem.status == "open"), count_materials().filter(StudyItem.status == "done"),
               count_materials().filter((StudyItem.status == "open") & (StudyItem.due_on < today)))
        .where(StudyItem.student_id.in_(ids)).group_by(StudyItem.student_id))}
    mastered = dict(db.execute(select(LearnerState.student_id, func.count()).where(
        LearnerState.student_id.in_(ids), LearnerState.state == "MASTERED").group_by(LearnerState.student_id)).all())
    seen = dict(db.execute(select(LoginSession.user_id, func.max(LoginSession.last_seen_at)).where(LoginSession.user_id.in_(ids))
                           .group_by(LoginSession.user_id)).all())
    scores = skill_averages(db, Attempt.student_id, [Attempt.student_id.in_(ids)])
    return [{"id": str(u.id), "code": u.code, "name": u.name, "open": study.get(u.id, (0, 0, 0))[0], "done": study.get(u.id, (0, 0, 0))[1],
             "late": study.get(u.id, (0, 0, 0))[2], "mastered": mastered.get(u.id, 0), "last_seen": seen.get(u.id),
             "scores": {s: scores.get(u.id, {}).get(s) for s in SKILLS}}
            for u in db.scalars(select(User).where(User.id.in_(ids), User.status == "active").order_by(User.name))]


def members(db: Session, rooms) -> dict[uuid.UUID, set[uuid.UUID]]:
    result: dict = {i: set() for i in rooms}
    for class_id, user_id in db.execute(select(ClassStudent.class_id, ClassStudent.user_id).join(User, User.id == ClassStudent.user_id).where(
            ClassStudent.class_id.in_(rooms), ClassStudent.ended_at.is_(None), User.status == "active")):
        result[class_id].add(user_id)
    return result


@router.get("/teaching")
def teacher_dashboard(request: Request, class_id: uuid.UUID | None = None, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Guru: kelas yang diajar. Admin dan kepala sekolah: semua kelas sekolahnya (PR-03, PR-05)."""
    rooms = visible_classes(db, ctx)
    if not any(ctx.has(r) for r in ("teacher", "principal", "school_admin")) or (class_id and class_id not in rooms):
        deny(db, request, ctx, "read_class", target=class_id)
    inside = members(db, rooms)
    chosen = inside[class_id] if class_id else set().union(*inside.values())
    people = learners(db, chosen)
    limit = now() - timedelta(days=current(db).values["srs"]["inactive_days"])
    waiting = db.scalar(select(func.count()).select_from(pending_reviews(chosen).subquery()))
    names = {r.id: r for r in db.scalars(select(SchoolClass).where(SchoolClass.id.in_(rooms)).order_by(SchoolClass.name))}
    teachers: dict = {}
    for i, name in db.execute(select(ClassTeacher.class_id, User.name).join(User, User.id == ClassTeacher.user_id).where(
            ClassTeacher.class_id.in_(rooms), ClassTeacher.ended_at.is_(None)).order_by(User.name)):
        teachers.setdefault(i, []).append(name)
    return {"classes": [{"id": str(i), "name": r.name, "grade": r.grade, "students": len(inside[i]), "teachers": teachers.get(i, [])}
                        for i, r in names.items()],
            "students": people, "to_review": waiting, "late": sum(p["late"] for p in people),
            "inactive": sum(p["last_seen"] is None or p["last_seen"] < limit for p in people)}


def pending_reviews(students):
    """Essay dan rekaman yang sudah dikirim tetapi belum punya nilai yang sah."""
    from ..models_content import Answer
    final = select(RubricScore.id).where(RubricScore.attempt_id == Answer.attempt_id, RubricScore.position == Answer.position,
                                         RubricScore.status == "final")
    return (select(Answer.attempt_id, Answer.position).join(Attempt, Attempt.id == Answer.attempt_id)
            .where(Attempt.status == "submitted", Attempt.student_id.in_(students), Answer.score.is_(None),
                   Answer.response.is_not(None), ~final.exists()))
