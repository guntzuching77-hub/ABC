"""ASM-01: bank soal. Soal platform dari Super Admin; soal guru perlu persetujuan kepala sekolah (BR-11)."""
import random
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import grading
from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models_content import QUESTION_KINDS, Answer, Media, Objective, Question, Subcompetency
from ..rbac import Ctx, context, deny
from ..schemas_billing import StatusInput
from ..schemas_content import QuestionData, RejectMaterial
from ..stamps import stamps
from .common import change, page_ok
from .tags import tag_json, usable_objective

router = APIRouter(prefix="/questions", tags=["questions"])
SAVE = [Depends(require_csrf)]


def manages(ctx: Ctx, row: Question) -> bool:
    if ctx.has("super_admin"):
        return row.school_id is None
    return bool(row.school_id) and row.school_id == ctx.school_id and (
        ctx.has("school_admin") or (ctx.has("teacher") and row.author_id == ctx.user.id))


def reviews(ctx: Ctx, row: Question) -> bool:
    return bool(row.school_id) and ctx.has("principal") and row.school_id == ctx.school_id


def may_read(db: Session, ctx: Ctx, row: Question) -> bool:
    """Guru dan sekolah melihat soal terbit milik platform dan sekolahnya, untuk menyusun assessment."""
    if manages(ctx, row) or reviews(ctx, row):
        return True
    staff = any(ctx.has(r) for r in ("teacher", "school_admin", "principal"))
    return staff and row.status == "published" and row.school_id in (None, ctx.school_id)


def used(db: Session, row: Question) -> bool:
    return bool(db.scalar(select(Answer.question_id).where(Answer.question_id == row.id).limit(1)))


def question_json(db: Session, ctx: Ctx, row: Question, *, full: bool = False):
    mine = manages(ctx, row)
    result = {"id": str(row.id), "code": row.code, "name": row.prompt[:120], "kind": row.kind, "difficulty": row.difficulty,
              "points": row.points, "status": row.status, "owner": "school" if row.school_id else "platform",
              "reject_reason": row.reject_reason, **tag_json(row.objective),
              "can_edit": mine and row.status != "submitted", "can_submit": mine and row.status in ("draft", "rejected"),
              "can_review": reviews(ctx, row) and row.status == "submitted",
              "can_toggle": (mine or reviews(ctx, row)) and row.status in ("published", "inactive"),
              "can_delete": mine and row.status != "submitted" and not used(db, row), **stamps(db, ctx, row)}
    if full:
        media = db.get(Media, row.media_id) if row.media_id else None
        result |= {"prompt": row.prompt, "data": row.data, "media_id": str(media.id) if media else None,
                   "media_kind": media.kind if media else None,
                   "preview": grading.student_view(grading.snapshot(row, row.objective.subcompetency.skill, random.Random()))}
    return result


@router.get("")
def list_questions(request: Request, q: str = "", kind: str = "", skill: str = "", status: str = "",
                   owner: Literal["", "platform", "school"] = "", difficulty: int | None = None,
                   sort: Literal["code", "updated", "difficulty"] = "updated", desc: bool = True, page: int = 1, size: int = 20,
                   ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    page_ok(page, size)
    if ctx.has("super_admin"):
        where = [Question.school_id.is_(None)]
    elif any(ctx.has(r) for r in ("teacher", "school_admin", "principal")):
        own = Question.school_id == ctx.school_id
        if not (ctx.has("school_admin") or ctx.has("principal")):
            own = own & ((Question.author_id == ctx.user.id) | (Question.status == "published"))
        where = [own | (Question.school_id.is_(None) & (Question.status == "published"))]
    else:
        deny(db, request, ctx, "list_questions")
    if kind:
        where.append(Question.kind == kind)
    if status:
        where.append(Question.status == status)
    if skill:
        where.append(Subcompetency.skill == skill)
    if difficulty:
        where.append(Question.difficulty == difficulty)
    if owner:
        where.append(Question.school_id.is_(None) if owner == "platform" else Question.school_id.is_not(None))
    if q.strip():
        where.append(Question.prompt.icontains(q.strip(), autoescape=True) | Question.code.icontains(q.strip(), autoescape=True))
    base = (select(Question).join(Objective, Objective.id == Question.objective_id)
            .join(Subcompetency, Subcompetency.id == Objective.subcompetency_id).where(*where))
    total = db.scalar(select(func.count()).select_from(base.with_only_columns(Question.id).subquery()))
    column = {"code": Question.code, "updated": Question.updated_at, "difficulty": Question.difficulty}[sort]
    rows = db.scalars(base.order_by(column.desc() if desc else column, Question.code).limit(size).offset((page - 1) * size))
    return {"total": total, "page": page, "size": size, "kinds": QUESTION_KINDS,
            "can_create": ctx.has("super_admin") or ctx.has("teacher") or ctx.has("school_admin"),
            "items": [question_json(db, ctx, r) for r in rows]}


def one_question(db: Session, request: Request, ctx: Ctx, question_id: uuid.UUID, action: str, check) -> Question:
    row = db.get(Question, question_id, with_for_update=True)
    if not row or not check(row):
        deny(db, request, ctx, action, target=question_id)
    return row


@router.get("/{question_id}")
def read_question(question_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = db.get(Question, question_id)
    if not row or not may_read(db, ctx, row):
        deny(db, request, ctx, "read_question", target=question_id)
    return question_json(db, ctx, row, full=True)


def checked(db: Session, data: QuestionData, row: Question) -> dict:
    usable_objective(db, data.objective_id, row.objective_id)
    body = grading.clean(data.kind, data.prompt, data.data)
    if body is None:
        fail(422, "bad_question")
    if data.media_id:
        media = db.get(Media, data.media_id)
        if not media or media.question_id != row.id:
            fail(422, "bad_media_ref")
    return {**data.model_dump(), "data": body}


@router.post("", status_code=201, dependencies=SAVE)
def create_question(data: QuestionData, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if ctx.has("super_admin"):
        school = None
    elif ctx.has("teacher") or ctx.has("school_admin"):
        school = ctx.school_id
    else:
        deny(db, request, ctx, "create_question")
    row = Question(school_id=school, author_id=ctx.user.id)
    for name, value in checked(db, data, row).items():
        setattr(row, name, value)
    db.add(row)
    db.flush()
    audit(db, request, "create_question", actor=ctx.user.id, target=row.id, school=school,
          detail={"after": {"code": row.code, "kind": row.kind}})
    db.commit()
    return question_json(db, ctx, row, full=True)


@router.patch("/{question_id}", dependencies=SAVE)
def update_question(question_id: uuid.UUID, data: QuestionData, request: Request, ctx: Ctx = Depends(context),
                    db: Session = Depends(get_db)):
    """Soal yang diubah kembali menjadi draf. Assessment yang sudah dikerjakan memakai salinan lama."""
    row = one_question(db, request, ctx, question_id, "update_question", lambda r: manages(ctx, r))
    if row.status == "submitted":
        fail(409, "under_review")
    if data.kind != row.kind and used(db, row):
        fail(409, "in_use")
    values = checked(db, data, row)
    changed = [k for k, v in values.items() if getattr(row, k) != v]
    for name in changed:
        setattr(row, name, values[name])
    if changed:
        row.status, row.reject_reason = "draft", None
        audit(db, request, "update_question", actor=ctx.user.id, target=row.id, school=row.school_id,
              detail={"after": {"code": row.code, "fields": ", ".join(changed)}})
    db.commit()
    return question_json(db, ctx, row, full=True)


@router.post("/{question_id}/submit", dependencies=SAVE)
def submit(question_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Soal platform langsung terbit; soal sekolah menunggu kepala sekolah."""
    row = one_question(db, request, ctx, question_id, "submit_question", lambda r: manages(ctx, r))
    if row.status not in ("draft", "rejected"):
        fail(409, "wrong_status")
    media = db.get(Media, row.media_id) if row.media_id else None
    if media and media.status != "ready":
        fail(409, "media_not_ready")
    change(db, request, ctx, row, {"status": "submitted" if row.school_id else "published", "reject_reason": None},
           "submit_question", school=row.school_id)
    db.commit()
    return question_json(db, ctx, row, full=True)


def decide(db: Session, request: Request, ctx: Ctx, question_id: uuid.UUID, status: str, reason: str | None):
    action = "approve_question" if status == "published" else "reject_question"
    row = one_question(db, request, ctx, question_id, action, lambda r: reviews(ctx, r))
    if row.status != "submitted":
        fail(409, "already_decided")
    change(db, request, ctx, row, {"status": status, "reject_reason": reason, "reviewed_by": ctx.user.id}, action,
           school=row.school_id)
    db.commit()
    return question_json(db, ctx, row, full=True)


@router.post("/{question_id}/approve", dependencies=SAVE)
def approve(question_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    return decide(db, request, ctx, question_id, "published", None)


@router.post("/{question_id}/reject", dependencies=SAVE)
def reject(question_id: uuid.UUID, data: RejectMaterial, request: Request, ctx: Ctx = Depends(context),
           db: Session = Depends(get_db)):
    return decide(db, request, ctx, question_id, "rejected", data.reason)


@router.post("/{question_id}/status", dependencies=SAVE)
def toggle(question_id: uuid.UUID, data: StatusInput, request: Request, ctx: Ctx = Depends(context),
           db: Session = Depends(get_db)):
    row = one_question(db, request, ctx, question_id, "update_question", lambda r: manages(ctx, r) or reviews(ctx, r))
    if row.status not in ("published", "inactive"):
        fail(409, "wrong_status")
    change(db, request, ctx, row, {"status": "published" if data.status == "active" else "inactive"}, "update_question",
           school=row.school_id)
    db.commit()
    return question_json(db, ctx, row, full=True)


@router.delete("/{question_id}", status_code=204, dependencies=SAVE)
def delete_question(question_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = one_question(db, request, ctx, question_id, "delete_question", lambda r: manages(ctx, r))
    if row.status == "submitted" or used(db, row):
        fail(409, "in_use")
    audit(db, request, "delete_question", actor=ctx.user.id, target=row.id, school=row.school_id,
          detail={"before": {"code": row.code}})
    db.delete(row)
    db.commit()
