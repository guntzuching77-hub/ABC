"""ADP-01, ENG-01, LRN-02: placement, latihan, dan assessment adaptif. Soal berikutnya dipilih setelah tiap jawaban."""
import random
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import clock, grading, learning
from ..adaptive import placement
from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import now
from ..models_content import Answer, Attempt, Objective, Question, Subcompetency
from ..parameters import current
from ..rbac import Ctx, context, deny
from ..schemas_learning import AdaptiveAnswer, StartAdaptive
from .assessments import pool
from .attempts import key_text, one_answer, owned, set_section, submit
from .users import latest_consent

router = APIRouter(prefix="/adaptive", tags=["adaptive"])
SAVE = [Depends(require_csrf)]


def questions(db: Session, attempt: Attempt, subcompetency_id=None) -> list[dict]:
    """Soal terbit yang boleh dipakai; rekaman hanya bila orang tua setuju (SYS-11)."""
    consent = latest_consent(db, attempt.student_id)
    section = {"skill": attempt.skill, "min_difficulty": 1, "max_difficulty": 10,
               "subcompetency_id": str(subcompetency_id) if subcompetency_id else None}
    found = pool(attempt.school_id, section, recording=bool(consent and consent["granted"]))
    rows = db.execute(found.where(Subcompetency.status == "active").with_only_columns(
        Question.id, Question.code, Question.difficulty, Question.kind, Objective.subcompetency_id))
    return [{"id": i, "code": code, "difficulty": level, "kind": kind, "subcompetency": sub} for i, code, level, kind, sub in rows]


def answers_of(db: Session, attempt: Attempt) -> list[Answer]:
    return list(db.scalars(select(Answer).where(Answer.attempt_id == attempt.id).order_by(Answer.position)))


def progress(attempt: Attempt, answers: list[Answer], p: dict) -> dict:
    if attempt.mode == "practice":
        wrong = bool(answers) and answers[-1].score is not None and answers[-1].score < 0.5
        return {"target": None, "done": len(answers) >= p["practice"]["items"], "reason": "PRACTICE_ITEMS", "wrong": wrong,
                "items": len(answers)}
    return placement.evaluate(learning.trail(answers, p["stopping"]), attempt.state["level"], p["placement"], p["stopping"])


def next_question(db: Session, attempt: Attempt) -> bool:
    """Tambahkan soal berikutnya. False bila assessment selesai atau soalnya habis."""
    p = learning.config_of(db, attempt).values
    answers = answers_of(db, attempt)
    state = progress(attempt, answers, p)
    if state["done"]:
        attempt.state = {**attempt.state, "current": None, "reason": state["reason"]}
        return False
    asked = {a.question_id for a in answers}
    options = [q for q in questions(db, attempt, attempt.subcompetency_id) if q["id"] not in asked]
    used: dict = {}
    for a in answers:
        used[a.subcompetency_id] = used.get(a.subcompetency_id, 0) + 1
    seen = dict(db.execute(select(Answer.question_id, func.count()).join(Attempt, Attempt.id == Answer.attempt_id)
                           .where(Attempt.student_id == attempt.student_id).group_by(Answer.question_id)).all())
    levels = attempt.state["levels"]  # latihan: level tiap subkompetensi saat dimulai
    rng = random.Random(f"{attempt.id}:{len(answers)}")
    if attempt.mode == "practice" and options:
        fewest = min(used.get(q["subcompetency"], 0) for q in options)
        sub = min((q["subcompetency"] for q in options if used.get(q["subcompetency"], 0) == fewest), key=str)
        options = [q for q in options if q["subcompetency"] == sub]
        state["target"] = levels.get(str(sub), attempt.state["level"])
    chosen = placement.pick(options, state["target"], used, seen, rng)
    if not chosen:
        attempt.state = {**attempt.state, "current": None, "reason": "NO_QUESTIONS_LEFT"}
        return False
    question = db.get(Question, chosen["id"])
    before = "" if not answers or answers[-1].score is None else \
        ", jawaban sebelumnya " + ("benar" if answers[-1].score >= 0.5 else "salah")
    name = question.objective.subcompetency.name
    db.add(Answer(attempt_id=attempt.id, position=len(answers), section=0, question_id=question.id,
                  subcompetency_id=question.objective.subcompetency_id,
                  reason=f"target level {state['target']}, soal level {question.difficulty}, {name}{before}"[:200],
                  snapshot=grading.snapshot(question, attempt.skill, rng)))
    attempt.state = {**attempt.state, "current": len(answers), "target": state["target"]}
    db.flush()
    return True


def adaptive_json(db: Session, attempt: Attempt, feedback: dict | None = None):
    p = learning.config_of(db, attempt).values
    place = attempt.state["current"] if attempt.status == "in_progress" else None
    question = None
    if place is not None:
        a = db.get(Answer, (attempt.id, place))
        question = {"position": place, "response": a.response, "seq": a.seq, **grading.student_view(a.snapshot)}
    count = db.scalar(select(func.count()).select_from(Answer).where(Answer.attempt_id == attempt.id))
    sub = db.get(Subcompetency, attempt.subcompetency_id) if attempt.subcompetency_id else None
    return {"id": str(attempt.id), "mode": attempt.mode, "skill": attempt.skill, "subcompetency": sub.name if sub else None,
            "status": attempt.status, "question": question, "number": count,
            "at_most": p["practice"]["items"] if attempt.mode == "practice" else p["stopping"]["max_items"],
            "reason": attempt.state.get("reason"), "scores": attempt.scores, "late": attempt.late, "feedback": feedback}


def allowed_check(db: Session, request: Request, ctx: Ctx, st) -> None:
    if learning.missing(db, st.student_id, st.subcompetency_id):
        fail(409, "locked")
    if st.state not in learning.READY_FOR_CHECK:
        fail(409, "not_ready_for_check")


@router.post("", dependencies=SAVE)
def start(data: StartAdaptive, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Mulai, atau lanjutkan yang terputus."""
    if not ctx.has("student") or not ctx.school_id:
        deny(db, request, ctx, "start_adaptive")
    running = db.scalar(select(Attempt).where(Attempt.student_id == ctx.user.id, Attempt.mode == data.mode,
                                              Attempt.skill == data.skill, Attempt.status == "in_progress").with_for_update())
    if running:
        from .attempts import settle
        settle(db, running)
        db.commit()
        if running.status == "in_progress":
            if data.subcompetency_id and running.subcompetency_id != data.subcompetency_id:
                fail(409, "finish_other_first")
            return adaptive_json(db, running)
    config = current(db)
    p = config.values
    subs = learning.subcompetencies(db, data.skill)
    if data.subcompetency_id and data.subcompetency_id not in {s.id for s in subs}:
        fail(422, "invalid_input")
    ids = [data.subcompetency_id] if data.subcompetency_id else [s.id for s in subs]
    states = learning.lock_states(db, ctx.user.id, ids)
    level = p["placement"]["start"]
    if data.mode == "placement":
        if not any(st.state in ("NOT_STARTED", "INITIAL_ASSESSMENT") for st in states.values()):
            fail(409, "already_placed")
    elif data.mode == "check":
        st = states[data.subcompetency_id]
        allowed_check(db, request, ctx, st)
        level = st.level or level
    elif data.subcompetency_id and learning.missing(db, ctx.user.id, data.subcompetency_id):
        fail(409, "locked")
    levels = {str(i): st.level for i, st in states.items() if st.level}
    end = now() + timedelta(hours=p["stopping"]["hours"])
    count = p["practice"]["items"] if data.mode == "practice" else p["stopping"]["max_items"]
    attempt = Attempt(mode=data.mode, skill=data.skill, subcompetency_id=data.subcompetency_id, student_id=ctx.user.id,
                      school_id=ctx.school_id, number=1, state={"current": None, "level": level, "levels": levels, "config_id": str(config.id)},
                      sections=[{"skill": data.skill, "minutes": p["stopping"]["hours"] * 60, "count": count,
                                 "started_at": now().isoformat(), "deadline": end.isoformat(), "finished_at": None}])
    attempt.number = 1 + db.scalar(select(func.count()).select_from(Attempt).where(
        Attempt.student_id == ctx.user.id, Attempt.mode == data.mode, Attempt.skill == data.skill))
    if data.mode != "practice":
        weight = sum(p["stopping"]["manual_weight"] if q["kind"] in grading.MANUAL else 1
                     for q in questions(db, attempt, data.subcompetency_id))
        if weight < p["stopping"]["min_items"]:  # lebih baik ditolak di awal daripada berakhir tanpa hasil
            fail(409, "bank_not_ready")
    db.add(attempt)
    try:
        db.flush()
    except IntegrityError:  # dua ketukan tombol bersamaan
        db.rollback()
        fail(409, "try_again")
    if data.mode == "placement":
        for st in states.values():
            if st.state == "NOT_STARTED":
                learning.step(db, config, st, ctx.school_id, "start", reason="STUDENT_STARTED", attempt=attempt)
    if not next_question(db, attempt):
        db.rollback()
        fail(409, "bank_not_ready")
    audit(db, request, f"start_{data.mode}", actor=ctx.user.id, target=attempt.id, school=ctx.school_id,
          detail={"after": {"skill": data.skill}})
    db.commit()
    return adaptive_json(db, attempt)


def mine(db: Session, request: Request, ctx: Ctx, attempt_id: uuid.UUID, action: str) -> Attempt:
    row = owned(db, request, ctx, attempt_id, action)
    if row.mode == "class":
        db.commit()
        fail(409, "wrong_mode")
    return row


@router.get("/{attempt_id}")
def read(attempt_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = mine(db, request, ctx, attempt_id, "read_attempt")
    db.commit()
    return adaptive_json(db, row)


def close(db: Session, request: Request, ctx: Ctx, row: Attempt):
    set_section(row, 0, finished_at=now().isoformat())
    if row.mode == "check":  # AC-11: tetap bisa dikerjakan, tetapi dicatat terlambat
        st = learning.lock_states(db, row.student_id, [row.subcompetency_id])[row.subcompetency_id]
        row.late = bool(st.due_on and clock.today() > st.due_on)
    submit(db, row, now())
    audit(db, request, f"submit_{row.mode}", actor=ctx.user.id, target=row.id, school=row.school_id,
          detail={"after": {"skill": row.skill, "late": row.late}})


@router.post("/{attempt_id}/answer", dependencies=SAVE)
def answer(attempt_id: uuid.UUID, data: AdaptiveAnswer, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Nilai jawaban ini lalu pilih soal berikutnya. Kiriman ulang untuk soal yang sudah dijawab diabaikan."""
    row = mine(db, request, ctx, attempt_id, "save_answer")
    if row.status != "in_progress" or row.state["current"] != data.position:
        db.commit()
        return adaptive_json(db, row)
    a = one_answer(db, request, ctx, row, data.position, "save_answer")
    if a.snapshot["kind"] == "recording":
        if data.response is not None:
            fail(422, "invalid_input")
    elif not grading.valid_response(a.snapshot, data.response):
        fail(422, "invalid_input")
    else:
        a.response = data.response
    a.saved_at, a.seq = now(), a.seq + 1
    a.score = grading.grade(a.snapshot, a.response)
    db.flush()
    feedback = None
    if row.mode == "practice" and a.snapshot["kind"] not in grading.MANUAL:
        feedback = {"score": a.score, "key": key_text(a.snapshot)}
    if not next_question(db, row):
        close(db, request, ctx, row)
    db.commit()
    return adaptive_json(db, row, feedback)


@router.post("/{attempt_id}/hint", dependencies=SAVE)
def ask_hint(attempt_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Hanya di latihan. Pemakaian bantuan dicatat sebagai bukti kemandirian (Independence)."""
    row = mine(db, request, ctx, attempt_id, "ask_hint")
    if row.mode != "practice" or row.status != "in_progress":
        db.commit()
        fail(409, "no_hint")
    a = one_answer(db, request, ctx, row, row.state["current"], "ask_hint")
    found = grading.hint(a.snapshot)
    if not found:
        fail(409, "no_hint")
    a.helped = True
    db.commit()
    return found


@router.post("/{attempt_id}/finish", dependencies=SAVE)
def finish(attempt_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Berhenti sebelum selesai. Assessment yang belum lengkap berakhir sebagai Evidence Pending (AC-05)."""
    row = mine(db, request, ctx, attempt_id, "finish_adaptive")
    if row.status == "in_progress":
        last = db.get(Answer, (row.id, row.state["current"])) if row.state["current"] is not None else None
        if last and last.saved_at is None:  # soal terakhir belum sempat dijawab: bukan jawaban salah
            db.delete(last)
        row.state = {**row.state, "current": None, "reason": "STOPPED_EARLY"}
        db.flush()
        close(db, request, ctx, row)
    db.commit()
    return adaptive_json(db, row)
