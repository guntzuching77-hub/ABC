"""ASM-02 sampai ASM-05: siswa mengerjakan assessment. Waktu, soal, dan nilai diatur server."""
import random
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Form, Request, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import grading, learning, scoring
from ..badges import award
from ..clock import WIB
from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import ClassStudent, ParentChild, User, now
from ..models_content import Answer, Assessment, AssessmentClass, Attempt
from ..models_learning import RubricScore
from ..notify import notify, parents
from ..rbac import Ctx, context, deny
from ..schemas_content import SaveAnswer
from .assessments import pool, visible_classes
from .settings import settings_of
from .users import latest_consent

router = APIRouter(tags=["attempts"])
SAVE = [Depends(require_csrf)]
GRACE = timedelta(seconds=20)          # jawaban terakhir yang terlambat di jalan
UPLOAD_GRACE = timedelta(minutes=10)   # rekaman yang masih diunggah ulang saat waktu habis
rng = random.SystemRandom()


def moment(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def live(row: Assessment) -> bool:
    return (row.status == "open" and (not row.opens_at or row.opens_at <= now())
            and (not row.closes_at or row.closes_at > now()))


def my_assessments(ctx: Ctx):
    return (select(Assessment).where(Assessment.school_id == ctx.school_id, Assessment.id.in_(
        select(AssessmentClass.assessment_id).join(ClassStudent, ClassStudent.class_id == AssessmentClass.class_id)
        .where(ClassStudent.user_id == ctx.user.id, ClassStudent.ended_at.is_(None)))))


# --- Perjalanan satu attempt ---
def position(attempt: Attempt) -> int | None:
    """Bagian pertama yang belum selesai."""
    return next((n for n, s in enumerate(attempt.sections) if not s["finished_at"]), None)


def set_section(attempt: Attempt, n: int, **values):
    attempt.sections = [{**s, **values} if i == n else s for i, s in enumerate(attempt.sections)]


def title(db: Session, attempt: Attempt) -> str:
    """Nama assessment guru, atau mode dan skill untuk yang dibuat mesin (diterjemahkan di layar)."""
    return db.get(Assessment, attempt.assessment_id).title if attempt.assessment_id else f"{attempt.mode}:{attempt.skill}"


def score(db: Session, attempt: Attempt):
    """Essay dan rekaman memakai nilai rubric yang sudah sah; tanpa itu, menunggu penilaian."""
    rubric = dict(db.execute(select(RubricScore.position, RubricScore.total).where(
        RubricScore.attempt_id == attempt.id, RubricScore.status == "final")).all())
    totals: dict = {}
    for row in db.scalars(select(Answer).where(Answer.attempt_id == attempt.id)):
        row.score = grading.grade(row.snapshot, row.response)
        if row.score is None and row.position in rubric:
            row.score = round(rubric[row.position] / 100, 4)
        points = row.snapshot["points"]
        part = totals.setdefault(row.snapshot["skill"], {"got": 0.0, "of": 0, "pending": 0})
        if row.score is None:
            part["pending"] += 1
        else:
            part["got"] += row.score * points
            part["of"] += points
    attempt.scores = {skill: {"score": round(100 * p["got"] / p["of"], 1) if p["of"] else None, "pending": p["pending"]}
                      for skill, p in totals.items()}


def submit(db: Session, attempt: Attempt, at: datetime):
    attempt.status, attempt.submitted_at = "submitted", at
    db.flush()
    score(db, attempt)
    scoring.request(db, attempt)
    finished(db, attempt)


def finished(db: Session, attempt: Attempt):
    """Setelah dikirim, atau setelah penilaian essay dan rekaman lengkap: pakai hasilnya, lalu beri tahu."""
    learning.process(db, attempt)
    if attempt.processed_at and attempt.mode != "practice":
        for user in (attempt.student_id, *parents(db, attempt.student_id)):
            notify(db, user, "result", {"title": title(db, attempt)}, key=f"result:{attempt.id}",
                   link="/my-learning" if user == attempt.student_id else "/children")
    award(db, attempt.student_id)


def settle(db: Session, attempt: Attempt):
    """Terapkan waktu yang sudah habis, walaupun siswa tidak pernah kembali."""
    if attempt.status != "in_progress":
        return
    n = position(attempt)
    end = moment(attempt.sections[n]["deadline"]) if n is not None else None
    if end and now() > end + GRACE:
        set_section(attempt, n, finished_at=end.isoformat())
        n = position(attempt)
    assessment = db.get(Assessment, attempt.assessment_id) if attempt.assessment_id else None
    if n is None:
        submit(db, attempt, end or now())
    elif not attempt.sections[n]["started_at"] and not live(assessment):
        submit(db, attempt, now())


def view(db: Session, attempt: Attempt):
    """Hanya soal bagian yang sedang berjalan, tanpa kunci."""
    n = position(attempt) if attempt.status == "in_progress" else None
    section = attempt.sections[n] if n is not None else None
    questions = []
    if section and section["started_at"]:
        for a in db.scalars(select(Answer).where(Answer.attempt_id == attempt.id, Answer.section == n).order_by(Answer.position)):
            questions.append({"position": a.position, "response": a.response, "seq": a.seq, **grading.student_view(a.snapshot)})
    end = moment(section["deadline"]) if section else None
    return {"id": str(attempt.id), "name": title(db, attempt), "mode": attempt.mode, "number": attempt.number, "status": attempt.status,
            "sections": [{"skill": s["skill"], "minutes": s["minutes"], "count": s["count"], "done": bool(s["finished_at"])}
                         for s in attempt.sections],
            "current": n, "running": bool(section and section["started_at"]),
            "seconds_left": max((end - now()).total_seconds(), 0) if end else None, "questions": questions,
            "scores": attempt.scores}


def owned(db: Session, request: Request, ctx: Ctx, attempt_id: uuid.UUID, action: str) -> Attempt:
    row = db.get(Attempt, attempt_id, with_for_update=True)
    if not row or not ctx.has("student") or row.student_id != ctx.user.id:
        deny(db, request, ctx, action, target=attempt_id)
    settle(db, row)
    return row


def classic(db: Session, row: Attempt) -> Attempt:
    """Assessment dari mesin punya jalurnya sendiri (routers/adaptive.py)."""
    if row.mode != "class":
        db.commit()
        fail(409, "wrong_mode")
    return row


@router.get("/my/assessments")
def list_mine(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if not ctx.has("student"):
        deny(db, request, ctx, "list_assessments")
    limit = settings_of(db, ctx.school_id)["assessment_repeats"]
    result = []
    done = select(Attempt.assessment_id).where(Attempt.student_id == ctx.user.id)
    rows = db.scalars(my_assessments(ctx).where(or_(Assessment.status == "open", Assessment.id.in_(done)))
                      .order_by(Assessment.created_at.desc()))
    for row in rows:
        attempts = list(db.scalars(select(Attempt).where(Attempt.assessment_id == row.id, Attempt.student_id == ctx.user.id)
                                   .order_by(Attempt.number)))
        for a in attempts:
            settle(db, a)
        running = next((a for a in attempts if a.status == "in_progress"), None)
        result.append({"id": str(row.id), "name": row.title, "note": row.note, "opens_at": row.opens_at, "closes_at": row.closes_at,
                       "sections": [{k: s[k] for k in ("skill", "minutes", "count")} for s in row.sections],
                       "open": live(row), "left": max(limit - len(attempts), 0), "limit": limit,
                       "running": str(running.id) if running else None,
                       "attempts": [{"id": str(a.id), "number": a.number, "status": a.status, "submitted_at": a.submitted_at,
                                     "scores": a.scores} for a in attempts if a.status == "submitted"]})
    db.commit()
    return result


def draw(db: Session, ctx: Ctx, row: Assessment, attempt: Attempt):
    """Soal diacak per siswa; yang belum pernah dikerjakannya didahulukan. Alasannya disimpan (FR-AL-05)."""
    seen = dict(db.execute(select(Answer.question_id, func.count()).join(Attempt, Attempt.id == Answer.attempt_id)
                           .where(Attempt.student_id == ctx.user.id).group_by(Answer.question_id)).all())
    # SYS-11: suara anak hanya direkam setelah orang tua menyetujui penyimpanan datanya.
    consent = latest_consent(db, ctx.user.id)
    recording = bool(consent and consent["granted"])
    taken: set = set()
    number = 0
    for n, section in enumerate(row.sections):
        found = [q for q in db.scalars(pool(row.school_id, section, recording=recording)) if q.id not in taken]
        if len(found) < section["count"]:
            fail(409, "not_enough_questions" if recording else "consent_needed")
        found.sort(key=lambda q: (seen.get(q.id, 0), rng.random()))
        chosen = found[:section["count"]]
        rng.shuffle(chosen)
        for question in chosen:
            taken.add(question.id)
            times = seen.get(question.id, 0)
            reason = (f"{section['skill']}, tingkat {section['min_difficulty']}-{section['max_difficulty']}, "
                      + ("belum pernah dikerjakan" if not times else f"pernah dikerjakan {times} kali"))
            db.add(Answer(attempt_id=attempt.id, position=number, section=n, question_id=question.id, reason=reason,
                          subcompetency_id=question.objective.subcompetency_id,
                          snapshot=grading.snapshot(question, section["skill"], rng)))
            number += 1


@router.post("/assessments/{assessment_id}/attempts", dependencies=SAVE)
def start_attempt(assessment_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Mulai baru, atau lanjutkan yang masih berjalan."""
    row = db.scalar(my_assessments(ctx).where(Assessment.id == assessment_id)) if ctx.has("student") else None
    if not row or row.status == "draft":
        deny(db, request, ctx, "start_assessment", target=assessment_id)
    attempts = list(db.scalars(select(Attempt).where(Attempt.assessment_id == row.id, Attempt.student_id == ctx.user.id)
                               .with_for_update()))
    for a in attempts:
        settle(db, a)
    db.commit()
    running = next((a for a in attempts if a.status == "in_progress"), None)
    if running:
        return view(db, running)
    if not live(row):
        fail(409, "assessment_closed")
    if len(attempts) >= settings_of(db, ctx.school_id)["assessment_repeats"]:
        fail(409, "no_attempts_left")
    blank = {"started_at": None, "deadline": None, "finished_at": None}
    attempt = Attempt(assessment_id=row.id, student_id=ctx.user.id, school_id=ctx.school_id, number=len(attempts) + 1,
                      sections=[{"skill": s["skill"], "minutes": s["minutes"], "count": s["count"], **blank} for s in row.sections])
    db.add(attempt)
    try:
        db.flush()
    except IntegrityError:  # dua ketukan tombol bersamaan
        db.rollback()
        return view(db, db.scalar(select(Attempt).where(Attempt.assessment_id == assessment_id, Attempt.student_id == ctx.user.id)
                                  .order_by(Attempt.number.desc()).limit(1)))
    draw(db, ctx, row, attempt)
    audit(db, request, "start_assessment", actor=ctx.user.id, target=row.id, school=ctx.school_id,
          detail={"after": {"code": row.code, "number": attempt.number}})
    db.commit()
    return view(db, attempt)


@router.get("/attempts/{attempt_id}")
def read_attempt(attempt_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = owned(db, request, ctx, attempt_id, "read_attempt")
    db.commit()
    return view(db, row)


@router.post("/attempts/{attempt_id}/sections/{n}/start", dependencies=SAVE)
def start_section(attempt_id: uuid.UUID, n: int, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Waktu bagian ini baru berjalan saat siswa siap."""
    row = classic(db, owned(db, request, ctx, attempt_id, "start_section"))
    if row.status == "in_progress" and position(row) == n and not row.sections[n]["started_at"]:
        end = now() + timedelta(minutes=row.sections[n]["minutes"])
        closes = db.get(Assessment, row.assessment_id).closes_at
        end = min(end, closes) if closes else end
        set_section(row, n, started_at=now().isoformat(), deadline=end.isoformat())
    db.commit()
    return view(db, row)


@router.post("/attempts/{attempt_id}/sections/{n}/finish", dependencies=SAVE)
def finish_section(attempt_id: uuid.UUID, n: int, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Aman dikirim ulang. Bagian yang selesai tidak bisa dibuka lagi."""
    row = classic(db, owned(db, request, ctx, attempt_id, "finish_section"))
    if row.status == "in_progress" and position(row) == n and row.sections[n]["started_at"]:
        set_section(row, n, finished_at=now().isoformat())
        if position(row) is None:
            submit(db, row, now())
            audit(db, request, "submit_assessment", actor=ctx.user.id, target=row.assessment_id, school=row.school_id,
                  detail={"after": {"number": row.number}})
    db.commit()
    return view(db, row)


def one_answer(db: Session, request: Request, ctx: Ctx, row: Attempt, place: int, action: str) -> Answer:
    answer = db.get(Answer, (row.id, place), with_for_update=True)
    if not answer:
        deny(db, request, ctx, action, target=row.id)
    return answer


@router.put("/attempts/{attempt_id}/answers/{place}", dependencies=SAVE)
def save_answer(attempt_id: uuid.UUID, place: int, data: SaveAnswer, request: Request, ctx: Ctx = Depends(context),
                db: Session = Depends(get_db)):
    row = classic(db, owned(db, request, ctx, attempt_id, "save_answer"))
    answer = one_answer(db, request, ctx, row, place, "save_answer")
    if row.status != "in_progress" or answer.section != position(row) or not row.sections[answer.section]["started_at"]:
        db.commit()
        fail(409, "section_closed")
    if not grading.valid_response(answer.snapshot, data.response) or answer.snapshot["kind"] == "recording":
        fail(422, "invalid_input")
    if data.seq > answer.seq:
        answer.response, answer.seq, answer.saved_at = data.response, data.seq, now()
    db.commit()
    return {"seq": answer.seq, "saved_at": answer.saved_at}


@router.post("/attempts/{attempt_id}/answers/{place}/recording", dependencies=SAVE)
def save_recording(attempt_id: uuid.UUID, place: int, file: UploadFile, request: Request, seq: int = Form(ge=1),
                   ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Boleh datang sampai 10 menit setelah waktu habis, karena internet lambat (PRD 6.5)."""
    from .media import store
    row = owned(db, request, ctx, attempt_id, "save_recording")
    answer = one_answer(db, request, ctx, row, place, "save_recording")
    section = row.sections[answer.section]
    if answer.snapshot["kind"] != "recording":
        fail(422, "invalid_input")
    if row.mode != "class" and row.state["current"] != place:
        db.commit()
        fail(409, "section_closed")
    ended = moment(section["finished_at"])
    if not section["started_at"] or (ended and now() > ended + UPLOAD_GRACE):
        db.commit()
        fail(409, "section_closed")
    if seq > answer.seq:
        media = store(db, "recording", file, ctx.user.id, attempt_id=row.id)
        if media.seconds and media.seconds > answer.snapshot["data"]["max_seconds"] + 5:
            db.rollback()
            fail(422, "recording_too_long")
        answer.response, answer.seq, answer.saved_at = {"media_id": str(media.id)}, seq, now()
        if row.status == "submitted":
            db.flush()
            score(db, row)
            scoring.request(db, row)
    db.commit()
    return {"seq": answer.seq, "saved_at": answer.saved_at, "response": answer.response}


# --- Melihat hasil satu attempt ---
def may_see(db: Session, ctx: Ctx, row: Attempt) -> bool:
    """Siswanya sendiri, guru kelasnya, atau admin dan kepala sekolahnya."""
    if ctx.has("student") and row.student_id == ctx.user.id:
        return True
    rooms = visible_classes(db, ctx) if row.school_id == ctx.school_id else set()
    return bool(rooms) and bool(db.scalar(select(ClassStudent.id).where(
        ClassStudent.user_id == row.student_id, ClassStudent.class_id.in_(rooms), ClassStudent.ended_at.is_(None)).limit(1)))


@router.get("/attempts/{attempt_id}/review")
def review(attempt_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Kunci hanya untuk staf sekolah. Siswa melihat jawabannya sendiri dan nilainya."""
    row = db.get(Attempt, attempt_id)
    if not row or not may_see(db, ctx, row):
        deny(db, request, ctx, "read_attempt", target=attempt_id)
    settle(db, row)
    db.commit()
    staff = row.student_id != ctx.user.id
    if not staff and row.status != "submitted":
        fail(409, "not_finished")
    answers = []
    rated = scoring.latest(db, row.id)
    for a in db.scalars(select(Answer).where(Answer.attempt_id == row.id).order_by(Answer.position)):
        item = {"rubric": scoring.rubric_json(db, rated.get(a.position), staff=staff), "position": a.position, "skill": a.snapshot["skill"], "score": a.score, "response": a.response,
                "saved_at": a.saved_at, **grading.student_view(a.snapshot)}
        if staff:
            item |= {"code": a.snapshot["code"], "key": a.snapshot["data"], "reason": a.reason}
        answers.append(item)
    student = db.get(User, row.student_id)
    return {"id": str(row.id), "name": title(db, row), "mode": row.mode, "late": row.late, "student": student.name,
            "student_id": str(student.id), "number": row.number,
            "status": row.status, "started_at": row.started_at, "submitted_at": row.submitted_at, "scores": row.scores,
            "answers": answers}


@router.get("/children/{student_id}/scores")
def child_scores(student_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Orang tua melihat nilai anaknya sendiri, tanpa isi soal."""
    if not ctx.has("parent") or not db.get(ParentChild, (ctx.user.id, student_id)):
        deny(db, request, ctx, "read_scores", target=student_id)
    rows = list(db.scalars(select(Attempt).where(Attempt.student_id == student_id).order_by(Attempt.started_at.desc())))
    for a in rows:
        settle(db, a)
    db.commit()
    return [{"id": str(a.id), "name": title(db, a), "mode": a.mode, "number": a.number, "status": a.status,
             "submitted_at": a.submitted_at, "scores": a.scores} for a in rows]


# --- Excel (ASM-05) ---
def text_of(snap: dict, response: dict | None) -> str:
    """Jawaban siswa dalam bentuk yang bisa dibaca."""
    if not response:
        return ""
    data, order = snap["data"], snap["order"]
    match snap["kind"]:
        case "multiple_choice":
            return data["options"][order[response["choice"]]]
        case "true_false":
            return "benar" if response["value"] else "salah"
        case "fill":
            return " | ".join(response["values"])
        case "match":
            return " | ".join(f"{p[0]} = {data['pairs'][order[v]][1] if v is not None else '-'}"
                              for p, v in zip(data["pairs"], response["pairs"]))
        case "order":
            return " ".join(data["words"][order[i]] for i in response["order"])
        case "essay":
            return response["text"]
    return "rekaman suara"


def key_text(snap: dict) -> str:
    data = snap["data"]
    match snap["kind"]:
        case "multiple_choice":
            return data["options"][data["correct"]]
        case "true_false":
            return "benar" if data["correct"] else "salah"
        case "fill":
            return " | ".join(" / ".join(b) for b in data["blanks"])
        case "match":
            return " | ".join(f"{a} = {b}" for a, b in data["pairs"])
        case "order":
            return " ".join(data["words"])
    return ""


def export_sheets(db: Session, row: Assessment, lines: list[dict]):
    def local(value):
        return value.astimezone(WIB).strftime("%Y-%m-%d %H:%M") if value else ""

    skills = list(dict.fromkeys(s["skill"] for s in row.sections))
    summary, detail = [], []
    status = {"not_started": "belum mulai", "in_progress": "sedang dikerjakan", "submitted": "selesai"}
    people = {}
    for x in lines:
        scores = x["scores"] or {}
        people[x["attempt_id"]] = x
        summary.append([x["code"], x["student"], x["class"], x["number"], status[x["status"]], local(x["started_at"]),
                        local(x["submitted_at"]), *(scores.get(s, {}).get("score") for s in skills),
                        sum(s["pending"] for s in scores.values())])
    wanted = [uuid.UUID(i) for i in people if i]
    for a in db.scalars(select(Answer).where(Answer.attempt_id.in_(wanted)).order_by(Answer.attempt_id, Answer.position)):
        who, snap = people[str(a.attempt_id)], a.snapshot
        detail.append([who["code"], who["student"], who["class"], who["number"], a.position + 1, snap["skill"], snap["code"],
                       snap["kind"], snap["difficulty"], snap["prompt"], text_of(snap, a.response), key_text(snap), snap["points"],
                       a.score, a.reason, local(a.saved_at)])
    return [("Ringkasan", ["kode", "nama", "kelas", "percobaan", "status", "mulai", "selesai", *(f"nilai {s}" for s in skills),
                           "menunggu penilaian"], summary),
            ("Jawaban", ["kode", "nama", "kelas", "percobaan", "nomor", "skill", "kode soal", "jenis", "tingkat", "soal", "jawaban",
                         "kunci", "bobot", "nilai (0-1)", "alasan dipilih", "disimpan"], detail)]
