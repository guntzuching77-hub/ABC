"""My Learning, Learning Map, tenggat, dan pencapaian (LRN-02, LRN-03, ADP-01, ADP-02, NTF-01, NTF-05, NTF-06)."""
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import clock, learning
from ..adaptive import fsm
from ..badges import award, badges_json
from ..content import student_materials, studies
from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import ClassStudent, User, now
from ..models_billing import SKILLS
from ..models_content import Attempt, Material, MaterialVersion, Objective, Subcompetency
from ..models_learning import Decision, LearnerProfile, LearnerState, LearningTask, StudyItem, count_materials
from ..parameters import current
from ..rbac import Ctx, context, deny
from ..schemas_learning import Goals, NewDate
from .common import org_names
from .profiles import readable

router = APIRouter(tags=["learning"])
SAVE = [Depends(require_csrf)]
UNFINISHED = ("NOT_STARTED", "INITIAL_ASSESSMENT")


def student(db: Session, request: Request, ctx: Ctx, action: str) -> User:
    if not ctx.has("student") or not ctx.school_id:
        deny(db, request, ctx, action)
    return ctx.user


def join_class_tasks(db: Session, student_id: uuid.UUID, school_id: uuid.UUID):
    """Siswa yang baru masuk kelas ikut mendapat tugas kelas yang masih berjalan."""
    from .teaching import give
    mine = select(StudyItem.task_id).where(StudyItem.student_id == student_id, StudyItem.task_id.is_not(None))
    rooms = select(ClassStudent.class_id).where(ClassStudent.user_id == student_id, ClassStudent.ended_at.is_(None))
    for task in db.scalars(select(LearningTask).where(LearningTask.school_id == school_id, LearningTask.status == "active",
                                                      LearningTask.class_id.in_(rooms), LearningTask.due_on >= clock.today(),
                                                      LearningTask.id.not_in(mine))):
        give(db, task, [student_id])


def item_json(row: StudyItem, version: MaterialVersion, sub: Subcompetency, task: LearningTask | None, teachers: dict, usable) -> dict:
    today = clock.today()
    return {"id": str(row.id), "material_id": str(row.material_id), "name": version.title, "summary": version.summary,
            "skill": sub.skill, "subcompetency": sub.name, "subcompetency_id": str(sub.id), "difficulty": version.difficulty,
            "status": row.status, "source": task.kind if task else "engine", "note": task.note if task else None,
            "teacher": teachers.get(task.teacher_id) if task else None, "due_on": row.due_on, "days_left": (row.due_on - today).days,
            "late": row.late or (row.status == "open" and today > row.due_on), "rescheduled": row.first_due_on is not None,
            "opened_at": row.opened_at, "completed_at": row.completed_at, "usable": row.material_id in usable}


def items_json(db: Session, student_id: uuid.UUID, school_id: uuid.UUID, limit: int = 100) -> list[dict]:
    rows = db.execute(select(StudyItem, MaterialVersion, Subcompetency, LearningTask)
                      .join(Material, Material.id == StudyItem.material_id).join(MaterialVersion, MaterialVersion.id == Material.live_id)
                      .join(Subcompetency, Subcompetency.id == StudyItem.subcompetency_id)
                      .outerjoin(LearningTask, LearningTask.id == StudyItem.task_id)
                      .where(StudyItem.student_id == student_id, StudyItem.school_id == school_id, StudyItem.status != "cancelled")
                      .order_by((StudyItem.status == "done"), StudyItem.completed_at.desc(), StudyItem.due_on, StudyItem.id).limit(limit)).all()
    teachers = org_names(db, User, [t.teacher_id for *_, t in rows if t])
    usable = student_materials(db, student_id, school_id)
    given = {(row.material_id, row.status) for row, _, _, task in rows if task}  # sudah ada di tugas guru: jangan tampil dua kali
    return [item_json(row, version, sub, task, teachers, usable) for row, version, sub, task in rows
            if task or (row.material_id, row.status) not in given]


@router.get("/my/learning")
def my_learning(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """LRN-02: semua yang harus dikerjakan, dalam satu permintaan supaya ringan di internet lambat."""
    user = student(db, request, ctx, "read_learning")
    join_class_tasks(db, user.id, ctx.school_id)
    learning.refresh(db, user.id, ctx.school_id)
    db.commit()
    states = dict(db.execute(select(LearnerState.subcompetency_id, LearnerState.state).where(LearnerState.student_id == user.id)).all())
    running = {(m, s): str(i) for m, s, i in db.execute(select(Attempt.mode, Attempt.skill, Attempt.id).where(
        Attempt.student_id == user.id, Attempt.status == "in_progress", Attempt.mode != "class"))}
    skills = []
    for skill in SKILLS:
        subs = learning.subcompetencies(db, skill)
        known = [states.get(s.id, "NOT_STARTED") for s in subs]
        skills.append({"skill": skill, "total": len(subs), "mastered": known.count("MASTERED"),
                       "placed": bool(known) and not any(s in UNFINISHED for s in known),
                       "placement": running.get(("placement", skill)), "practice": running.get(("practice", skill)),
                       "check": running.get(("check", skill))})
    profile = db.get(LearnerProfile, user.id)
    return {"items": items_json(db, user.id, ctx.school_id), "skills": skills,
            "goals": {"goals": profile.goals, "focus": profile.focus, "confidence": profile.confidence} if profile else None}


@router.put("/my/goals", dependencies=SAVE)
def save_goals(data: Goals, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """ADP-01: pertanyaan awal."""
    user = student(db, request, ctx, "save_goals")
    row = db.get(LearnerProfile, user.id) or LearnerProfile(student_id=user.id)
    row.goals, row.focus, row.confidence, row.answered_at = data.goals, data.focus, data.confidence, now()
    db.add(row)
    audit(db, request, "save_goals", actor=user.id, target=user.id, school=ctx.school_id)
    db.commit()
    return data


def open_items(db: Session, ctx: Ctx, material_id: uuid.UUID) -> list[StudyItem]:
    return list(db.scalars(select(StudyItem).where(StudyItem.student_id == ctx.user.id, StudyItem.material_id == material_id,
                                                   StudyItem.school_id == ctx.school_id, StudyItem.status == "open").with_for_update()))


def opened(db: Session, ctx: Ctx, material_id: uuid.UUID):
    """Dipanggil saat siswa membuka materi (routers/materials.py)."""
    for row in open_items(db, ctx, material_id):
        row.opened_at = row.opened_at or now()


@router.post("/materials/{material_id}/complete", dependencies=SAVE)
def complete(material_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """LRN-03: selesai membaca. Tidak mengubah mastery (AC-08)."""
    user = student(db, request, ctx, "complete_material")
    if not studies(db, ctx, material_id):
        deny(db, request, ctx, "complete_material", target=material_id)
    rows = open_items(db, ctx, material_id)
    if rows and any(r.opened_at is None for r in rows):
        fail(409, "open_first")
    for row in rows:
        row.status, row.completed_at, row.late = "done", now(), clock.today() > row.due_on
    if rows:
        audit(db, request, "complete_material", actor=user.id, target=material_id, school=ctx.school_id,
              detail={"after": {"late": any(r.late for r in rows)}})
        db.flush()
        learning.material_done(db, user.id, ctx.school_id, rows[0].subcompetency_id)
        award(db, user.id)
    db.commit()
    return {"ok": True}


def new_date(row, due_on, config):
    """AC-11: jadwal hanya boleh diganti satu kali, ke depan, dan tidak lebih lama dari satu periode tenggat."""
    srs = config.values["srs"]
    if row.first_due_on or not srs["reschedules"]:
        fail(409, "already_rescheduled")
    if not clock.today() <= due_on <= clock.today() + timedelta(days=srs["deadline_days"]):
        fail(422, "bad_due_date")
    row.first_due_on, row.due_on = row.due_on, due_on


@router.post("/my/items/{item_id}/reschedule", dependencies=SAVE)
def reschedule_item(item_id: uuid.UUID, data: NewDate, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    user = student(db, request, ctx, "reschedule")
    row = db.get(StudyItem, item_id, with_for_update=True)
    if not row or row.student_id != user.id or row.status != "open":
        deny(db, request, ctx, "reschedule", target=item_id)
    before = row.due_on
    new_date(row, data.due_on, current(db))
    if not row.task_id:  # tenggat learning map: materi dan assessment berikutnya bergeser bersama
        st = learning.lock_states(db, user.id, [row.subcompetency_id])[row.subcompetency_id]
        st.first_due_on, st.due_on = st.due_on, data.due_on
    audit(db, request, "reschedule", actor=user.id, target=row.material_id, school=ctx.school_id,
          detail={"before": {"due_on": str(before)}, "after": {"due_on": str(data.due_on)}})
    db.commit()
    return {"due_on": row.due_on}


@router.post("/my/map/{subcompetency_id}/reschedule", dependencies=SAVE)
def reschedule_map(subcompetency_id: uuid.UUID, data: NewDate, request: Request, ctx: Ctx = Depends(context),
                   db: Session = Depends(get_db)):
    """Ganti jadwal assessment berikutnya untuk satu subkompetensi."""
    user = student(db, request, ctx, "reschedule")
    st = db.get(LearnerState, (user.id, subcompetency_id), with_for_update=True)
    if not st or not st.due_on or st.state in ("MASTERED", *UNFINISHED):
        deny(db, request, ctx, "reschedule", target=subcompetency_id)
    before = st.due_on
    new_date(st, data.due_on, current(db))
    for row in db.scalars(select(StudyItem).where(StudyItem.student_id == user.id, StudyItem.task_id.is_(None), StudyItem.status == "open",
                                                  StudyItem.subcompetency_id == subcompetency_id)):
        row.first_due_on, row.due_on = row.due_on, data.due_on
    audit(db, request, "reschedule", actor=user.id, target=subcompetency_id, school=ctx.school_id,
          detail={"before": {"due_on": str(before)}, "after": {"due_on": str(data.due_on)}})
    db.commit()
    return {"due_on": st.due_on}


# --- Learning Map (ADP-02) ---
def map_json(db: Session, student_id: uuid.UUID, school_id: uuid.UUID | None) -> dict:
    subs = list(db.scalars(select(Subcompetency).where(Subcompetency.status == "active").order_by(Subcompetency.code)))
    names = {s.id: s.name for s in subs}
    states = {st.subcompetency_id: st for st in db.scalars(select(LearnerState).where(LearnerState.student_id == student_id))}
    mastered = {i for i, st in states.items() if st.state == "MASTERED"}
    needs, finished = learning.prerequisites(db), learning.completion(db, student_id)
    goals: dict = {}
    for sub, name in db.execute(select(Objective.subcompetency_id, Objective.name).where(Objective.status == "active").order_by(Objective.code)):
        goals.setdefault(sub, []).append(name)
    items: dict = {}
    for row, title in db.execute(select(StudyItem, MaterialVersion.title).join(Material, Material.id == StudyItem.material_id)
                                 .join(MaterialVersion, MaterialVersion.id == Material.live_id)
                                 .where(StudyItem.student_id == student_id, StudyItem.status == "open", StudyItem.task_id.is_(None))):
        items[row.subcompetency_id] = {"id": str(row.material_id), "name": title}
    skills: dict = {s: [] for s in SKILLS}
    today = clock.today()
    for s in subs:
        st = states.get(s.id) or LearnerState(state="NOT_STARTED", evidence={}, failures=0)
        unmet = needs.get(s.id, set()) - mastered
        status = fsm.shown(st.state, not unmet, st.evidence)
        active = st.due_on and st.state not in ("MASTERED", *UNFINISHED)
        action = "prerequisite" if status == "locked" else fsm.ACTIONS[st.state]
        if status == "evidence_pending" and st.evidence.get("pending"):
            action = "wait"
        skills[s.skill].append({
            "id": str(s.id), "code": s.code, "name": s.name, "is_draft": s.is_draft, "status": status, "level": st.level,
            "completion": finished.get(s.id, "not_started"), "evidence": {k: st.evidence.get(k) for k in ("score", "items", "at", "attempt_id", "late")},
            "prerequisites": [{"id": str(i), "name": names.get(i, "–"), "met": i in mastered} for i in needs.get(s.id, set())],
            "objectives": goals.get(s.id, []), "action": action, "reason": "PREREQUISITE_NOT_MET" if status == "locked" else st.reason,
            "material": items.get(s.id) if status != "locked" else None, "due_on": st.due_on if active else None,
            "days_left": (st.due_on - today).days if active else None, "rescheduled": bool(active and st.first_due_on),
            "mastered_at": st.mastered_at})
    return {"skills": [{"skill": k, "items": v} for k, v in skills.items()]}


@router.get("/my/learning-map")
def my_map(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    user = student(db, request, ctx, "read_learning_map")
    return {"student": {"id": str(user.id), "name": user.name}, **map_json(db, user.id, ctx.school_id)}


@router.get("/users/{student_id}/learning-map")
def student_map(student_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """NTF-06, LRN-04: orang tua, guru yang ditugaskan, dan pengelola sekolahnya."""
    user = readable(db, request, ctx, student_id)
    return {"student": {"id": str(user.id), "name": user.name}, **map_json(db, user.id, ctx.school_id)}


@router.patch("/users/{student_id}/learning-map/{subcompetency_id}", dependencies=SAVE)
def change_map(student_id: uuid.UUID, subcompetency_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context),
               db: Session = Depends(get_db)):
    """AC-13: status mastery hanya ditentukan mesin. Siapa pun yang mencoba mengubahnya ditolak dan dicatat."""
    deny(db, request, ctx, "change_mastery", target=student_id)


@router.get("/users/{student_id}/decisions")
def decisions(student_id: uuid.UUID, request: Request, subcompetency_id: uuid.UUID | None = None, ctx: Ctx = Depends(context),
              db: Session = Depends(get_db)):
    """NTF-04, NFR-AL-06: alasan keputusan mesin untuk guru dan pengelola."""
    user = readable(db, request, ctx, student_id)
    if user.id == ctx.user.id or not any(ctx.has(r) for r in ("teacher", "principal", "school_admin", "foundation")):
        deny(db, request, ctx, "read_decisions", target=student_id)
    from ..models_learning import ConfigVersion
    query = (select(Decision, Subcompetency.name, ConfigVersion.number).outerjoin(Subcompetency, Subcompetency.id == Decision.subcompetency_id)
             .join(ConfigVersion, ConfigVersion.id == Decision.config_id).where(Decision.student_id == student_id))
    if subcompetency_id:
        query = query.where(Decision.subcompetency_id == subcompetency_id)
    return [{"id": str(d.id), "at": d.at, "subcompetency": name, "rule": d.rule, "reason": d.reason, "version": number,
             "evidence": d.evidence, "output": d.output} for d, name, number in db.execute(query.order_by(Decision.at.desc()).limit(100))]


@router.get("/my/badges")
def my_badges(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    return badges_json(db, student(db, request, ctx, "read_badges").id)


# --- Perkembangan (ST-10, PA-01, TE-07) ---
def progress_json(db: Session, student_id: uuid.UUID) -> dict:
    rows = list(db.scalars(select(Attempt).where(Attempt.student_id == student_id, Attempt.status == "submitted", Attempt.mode != "practice")
                           .order_by(Attempt.submitted_at.desc()).limit(100)))
    from .attempts import title
    study = dict(db.execute(select(StudyItem.status, count_materials()).where(StudyItem.student_id == student_id).group_by(StudyItem.status)).all())
    late = db.scalar(select(count_materials()).where(StudyItem.student_id == student_id, StudyItem.status != "cancelled", (
        StudyItem.late | ((StudyItem.status == "open") & (StudyItem.due_on < clock.today())))))
    practices = db.scalar(select(func.count()).select_from(Attempt).where(Attempt.student_id == student_id, Attempt.mode == "practice",
                                                                         Attempt.status == "submitted"))
    return {"done": study.get("done", 0), "open": study.get("open", 0), "late": late, "practices": practices,
            "attempts": [{"id": str(a.id), "name": title(db, a), "mode": a.mode, "submitted_at": a.submitted_at, "scores": a.scores,
                          "late": a.late} for a in rows], "badges": [b for b in badges_json(db, student_id) if b["earned_at"]]}


@router.get("/my/progress")
def my_progress(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    return progress_json(db, student(db, request, ctx, "read_progress").id)


@router.get("/users/{student_id}/progress")
def student_progress(student_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    user = readable(db, request, ctx, student_id)
    return {"student": {"id": str(user.id), "name": user.name}, **progress_json(db, user.id)}
