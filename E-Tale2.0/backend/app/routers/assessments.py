"""ASM-02, ASM-05: guru menyusun assessment untuk kelasnya, membuka, menutup, dan melihat hasil."""
import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..excel import workbook
from ..models import ClassStudent, ClassTeacher, SchoolClass, User, now
from ..models_content import Assessment, AssessmentClass, Attempt, Objective, Question, Subcompetency
from ..rbac import Ctx, context, deny, scope
from ..schemas_content import AssessmentData, AssessmentStatus
from ..stamps import stamps
from .common import change, need

router = APIRouter(prefix="/assessments", tags=["assessments"])
SAVE = [Depends(require_csrf)]


def taught(db: Session, ctx: Ctx) -> set[uuid.UUID]:
    return set(db.scalars(select(ClassTeacher.class_id).join(SchoolClass, SchoolClass.id == ClassTeacher.class_id)
                          .where(ClassTeacher.user_id == ctx.user.id, ClassTeacher.ended_at.is_(None),
                                 SchoolClass.school_id == ctx.school_id)))


def visible_classes(db: Session, ctx: Ctx) -> set[uuid.UUID]:
    """Kelas yang hasilnya boleh dilihat: guru hanya kelasnya, admin dan kepala sekolah semua kelas sekolah."""
    if ctx.has("school_admin") or ctx.has("principal"):
        return set(db.scalars(select(SchoolClass.id).where(SchoolClass.school_id == ctx.school_id)))
    return taught(db, ctx) if ctx.has("teacher") else set()


def classes_of(db: Session, row: Assessment) -> dict[uuid.UUID, str]:
    return dict(db.execute(select(SchoolClass.id, SchoolClass.name).join(AssessmentClass, AssessmentClass.class_id == SchoolClass.id)
                           .where(AssessmentClass.assessment_id == row.id).order_by(SchoolClass.name)).all())


def edits(ctx: Ctx, row: Assessment) -> bool:
    return ctx.has("teacher") and row.school_id == ctx.school_id and row.author_id == ctx.user.id


def pool(school_id: uuid.UUID, section: dict, *, recording: bool = True):
    """Soal terbit yang cocok dengan satu bagian: milik platform atau sekolah ini."""
    query = (select(Question).join(Objective, Objective.id == Question.objective_id)
             .join(Subcompetency, Subcompetency.id == Objective.subcompetency_id)
             .where(Question.status == "published", or_(Question.school_id.is_(None), Question.school_id == school_id),
                    Subcompetency.skill == section["skill"],
                    Question.difficulty.between(section["min_difficulty"], section["max_difficulty"])))
    if section.get("subcompetency_id"):
        query = query.where(Subcompetency.id == uuid.UUID(section["subcompetency_id"]))
    return query if recording else query.where(Question.kind != "recording")


def assessment_json(db: Session, ctx: Ctx, row: Assessment):
    rooms = classes_of(db, row)
    done = db.scalar(select(func.count()).select_from(Attempt).where(Attempt.assessment_id == row.id))
    return {"id": str(row.id), "code": row.code, "name": row.title, "note": row.note, "status": row.status,
            "sections": row.sections, "minutes": sum(s["minutes"] for s in row.sections),
            "questions": sum(s["count"] for s in row.sections), "skills": list(dict.fromkeys(s["skill"] for s in row.sections)),
            "classes": [{"id": str(i), "name": n} for i, n in rooms.items()], "opens_at": row.opens_at,
            "closes_at": row.closes_at, "attempts": done, "can_edit": edits(ctx, row), "can_edit_sections": edits(ctx, row) and
            row.status == "draft" and not done, **stamps(db, ctx, row)}


@router.get("")
def list_assessments(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if not any(ctx.has(r) for r in ("teacher", "school_admin", "principal")):
        deny(db, request, ctx, "list_assessments")
    rooms = visible_classes(db, ctx)
    rows = db.scalars(select(Assessment).where(Assessment.school_id == ctx.school_id, or_(
        Assessment.author_id == ctx.user.id, (Assessment.status != "draft") & Assessment.id.in_(
            select(AssessmentClass.assessment_id).where(AssessmentClass.class_id.in_(rooms)))))
        .order_by(Assessment.created_at.desc()))
    return [assessment_json(db, ctx, r) for r in rows]


@router.post("/pool")
def pool_size(data: AssessmentData, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Berapa soal yang tersedia untuk tiap bagian."""
    need(db, request, ctx, "assessment", "C", "create_assessment")
    return [db.scalar(select(func.count()).select_from(pool(ctx.school_id, s).subquery()))
            for s in data.model_dump(mode="json")["sections"]]


def one_assessment(db: Session, request: Request, ctx: Ctx, row_id: uuid.UUID, action: str) -> Assessment:
    row = db.get(Assessment, row_id, with_for_update=True)
    if not row or not edits(ctx, row):
        deny(db, request, ctx, action, target=row_id)
    return row


def set_classes(db: Session, request: Request, ctx: Ctx, row: Assessment, ids: list[uuid.UUID]):
    wanted, old = set(ids), set(classes_of(db, row))
    if not (wanted - old) <= taught(db, ctx):
        deny(db, request, ctx, "save_assessment")
    if old - wanted and row.status != "draft":
        fail(409, "assessment_running")
    db.execute(delete(AssessmentClass).where(AssessmentClass.assessment_id == row.id, AssessmentClass.class_id.in_(old - wanted)))
    db.add_all(AssessmentClass(assessment_id=row.id, class_id=i) for i in wanted - old)
    db.flush()


@router.post("", status_code=201, dependencies=SAVE)
def create_assessment(data: AssessmentData, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    schools = need(db, request, ctx, "assessment", "C", "create_assessment")
    if ctx.school_id not in schools:
        deny(db, request, ctx, "create_assessment")
    row = Assessment(school_id=ctx.school_id, author_id=ctx.user.id, title=data.title, note=data.note,
                     sections=data.model_dump(mode="json")["sections"], opens_at=data.opens_at, closes_at=data.closes_at)
    db.add(row)
    db.flush()
    set_classes(db, request, ctx, row, data.class_ids)
    audit(db, request, "create_assessment", actor=ctx.user.id, target=row.id, school=row.school_id,
          detail={"after": {"code": row.code, "title": row.title}})
    db.commit()
    return assessment_json(db, ctx, row)


@router.patch("/{row_id}", dependencies=SAVE)
def update_assessment(row_id: uuid.UUID, data: AssessmentData, request: Request, ctx: Ctx = Depends(context),
                      db: Session = Depends(get_db)):
    """Setelah dibuka, bagian soal tidak bisa diubah; judul, waktu, dan tambahan kelas masih bisa."""
    row = one_assessment(db, request, ctx, row_id, "update_assessment")
    sections = data.model_dump(mode="json")["sections"]
    if sections != row.sections:
        if row.status != "draft" or db.scalar(select(Attempt.id).where(Attempt.assessment_id == row.id).limit(1)):
            fail(409, "assessment_running")
        row.sections = sections
        audit(db, request, "update_assessment", actor=ctx.user.id, target=row.id, school=row.school_id,
              detail={"after": {"code": row.code, "fields": "sections"}})
    set_classes(db, request, ctx, row, data.class_ids)
    values = {"title": data.title, "note": data.note, "opens_at": data.opens_at, "closes_at": data.closes_at}
    changed = [k for k, v in values.items() if getattr(row, k) != v]
    for name in changed:
        setattr(row, name, values[name])
    if changed:
        audit(db, request, "update_assessment", actor=ctx.user.id, target=row.id, school=row.school_id,
              detail={"after": {"code": row.code, "fields": ", ".join(changed)}})
    db.commit()
    return assessment_json(db, ctx, row)


@router.post("/{row_id}/status", dependencies=SAVE)
def set_status(row_id: uuid.UUID, data: AssessmentStatus, request: Request, ctx: Ctx = Depends(context),
               db: Session = Depends(get_db)):
    row = one_assessment(db, request, ctx, row_id, "update_assessment")
    if data.status == "open":
        for section in row.sections:
            if db.scalar(select(func.count()).select_from(pool(row.school_id, section).subquery())) < section["count"]:
                fail(409, "not_enough_questions")
        if row.closes_at and row.closes_at <= now():
            fail(409, "already_closed")
    elif row.status == "draft":
        fail(409, "wrong_status")
    change(db, request, ctx, row, {"status": data.status}, "update_assessment", school=row.school_id)
    db.commit()
    return assessment_json(db, ctx, row)


@router.delete("/{row_id}", status_code=204, dependencies=SAVE)
def delete_assessment(row_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Hanya draf buatan sendiri yang belum pernah dikerjakan."""
    row = one_assessment(db, request, ctx, row_id, "delete_assessment")
    if row.status != "draft" or db.scalar(select(Attempt.id).where(Attempt.assessment_id == row.id).limit(1)):
        fail(409, "in_use")
    audit(db, request, "delete_assessment", actor=ctx.user.id, target=row.id, school=row.school_id,
          detail={"before": {"code": row.code}})
    db.delete(row)
    db.commit()


# --- Hasil ---
def results(db: Session, request: Request, ctx: Ctx, row_id: uuid.UUID, action: str):
    from .attempts import settle
    row = db.get(Assessment, row_id)
    rooms = classes_of(db, row) if row else {}
    seen = visible_classes(db, ctx) & set(rooms)
    if not row or row.school_id not in (scope(db, ctx, "assessment", "R") or set()) or not (seen or edits(ctx, row)):
        deny(db, request, ctx, action, target=row_id)
    students = db.execute(select(User, ClassStudent.class_id).join(ClassStudent, ClassStudent.user_id == User.id)
                          .where(ClassStudent.class_id.in_(seen), ClassStudent.ended_at.is_(None)).order_by(User.name)).all()
    attempts: dict = {}
    for a in db.scalars(select(Attempt).where(Attempt.assessment_id == row.id,
                                              Attempt.student_id.in_([u.id for u, _ in students])).order_by(Attempt.number)):
        settle(db, a)
        attempts.setdefault(a.student_id, []).append(a)
    db.commit()
    lines = []
    for user, class_id in students:
        for a in attempts.get(user.id) or [None]:
            lines.append({"id": str(a.id) if a else f"none-{user.id}", "attempt_id": str(a.id) if a else None,
                          "code": user.code, "student": user.name, "class": rooms[class_id], "number": a.number if a else None,
                          "status": a.status if a else "not_started", "started_at": a.started_at if a else None,
                          "submitted_at": a.submitted_at if a else None, "scores": a.scores if a else None})
    return row, lines


@router.get("/{row_id}/results")
def read_results(row_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row, lines = results(db, request, ctx, row_id, "read_results")
    return {"assessment": assessment_json(db, ctx, row), "items": lines}


@router.get("/{row_id}/results/export")
def export_results(row_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    from .attempts import export_sheets
    row, lines = results(db, request, ctx, row_id, "export_results")
    audit(db, request, "export_results", actor=ctx.user.id, target=row.id, school=row.school_id,
          detail={"after": {"code": row.code, "rows": len(lines)}})
    db.commit()
    return workbook(export_sheets(db, row, lines), f"hasil-{row.code}.xlsx")
