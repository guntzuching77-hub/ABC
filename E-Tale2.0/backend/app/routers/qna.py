"""Menu Tanya Jawab (Q&A): pertanyaan umum sesuai role, dan pertanyaan pengguna yang dijawab Super Admin."""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import User, UserRole, now
from ..models_qna import Faq, HelpQuestion
from ..notify import notify
from ..rbac import ORDER, SA, Ctx, context
from ..schemas_qna import FaqData, HelpAnswer, NewHelpQuestion
from ..stamps import stamps
from .common import change, need, one, page_ok, platform, school_names, user_names

router = APIRouter(prefix="/qna", tags=["qna"])
SAVE = [Depends(require_csrf)]
MAX_WAITING = 10  # pertanyaan yang belum dijawab per pengguna


def faq_json(db: Session, ctx: Ctx, row: Faq) -> dict:
    shown = {"id": str(row.id), "question": [row.question_id, row.question_en or row.question_id],
             "answer": [row.answer_id, row.answer_en or row.answer_id]}
    if ctx.has(SA):
        shown |= {"roles": row.roles, "question_en": row.question_en, "answer_en": row.answer_en, "position": row.position,
                  "published": row.published, **stamps(db, ctx, row)}
    return shown


@router.get("")
def list_faqs(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    need(db, request, ctx, "qna", "R", "list_qna")
    rows = db.scalars(select(Faq).order_by(Faq.position, Faq.created_at, Faq.id))
    mine = {r.role for r in ctx.roles}
    return [faq_json(db, ctx, r) for r in rows if ctx.has(SA) or (r.published and (not r.roles or mine & set(r.roles)))]


@router.post("", status_code=201, dependencies=SAVE)
def create_faq(data: FaqData, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "qna", "U", "create_faq")
    row = Faq(**data.model_dump())
    db.add(row)
    db.flush()
    audit(db, request, "create_faq", actor=ctx.user.id, target=row.id, detail={"after": {"question": row.question_id}})
    db.commit()
    return faq_json(db, ctx, row)


@router.put("/{faq_id}", dependencies=SAVE)
def update_faq(faq_id: uuid.UUID, data: FaqData, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "qna", "U", "update_faq", faq_id)
    change(db, request, ctx, one(db, request, ctx, Faq, faq_id, "update_faq"), data.model_dump(), "update_faq")
    db.commit()
    return faq_json(db, ctx, db.get(Faq, faq_id))


@router.delete("/{faq_id}", status_code=204, dependencies=SAVE)
def delete_faq(faq_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "qna", "D", "delete_faq", faq_id)
    row = one(db, request, ctx, Faq, faq_id, "delete_faq")
    audit(db, request, "delete_faq", actor=ctx.user.id, target=row.id, detail={"before": {"question": row.question_id}})
    db.delete(row)
    db.commit()


@router.get("/questions")
def list_questions(request: Request, status: Literal["", "waiting", "answered"] = "", role: str = "", page: int = 1, size: int = 20,
                   desc: bool = False, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Super Admin melihat semuanya dengan nama samaran; yang lain hanya pertanyaannya sendiri."""
    need(db, request, ctx, "qna", "R", "list_qna")
    page_ok(page, size)
    base = select(HelpQuestion)
    if not ctx.has(SA):
        base = base.where(HelpQuestion.user_id == ctx.user.id)
    if status:
        base = base.where(HelpQuestion.answered_at.is_(None) if status == "waiting" else HelpQuestion.answered_at.is_not(None))
    if role:
        base = base.where(HelpQuestion.role == role)
    total = db.scalar(select(func.count()).select_from(base.subquery()))
    order = HelpQuestion.created_at.desc() if desc else HelpQuestion.created_at
    rows = db.scalars(base.order_by(order, HelpQuestion.id).limit(size).offset((page - 1) * size)).all()
    names, schools = user_names(db, ctx, {r.user_id for r in rows}), school_names(db, {r.school_id for r in rows})
    return {"total": total, "page": page, "size": size, "items": [
        {"id": str(r.id), "question": r.question, "answer": r.answer, "at": r.created_at, "answered_at": r.answered_at,
         "from": names.get(r.user_id), "role": r.role, "school": schools.get(r.school_id)} for r in rows]}


@router.post("/questions", status_code=201, dependencies=SAVE)
def ask(data: NewHelpQuestion, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    need(db, request, ctx, "qna", "C", "ask_question")
    db.get(User, ctx.user.id, with_for_update=True)  # dua kiriman bersamaan tidak bisa melewati batas
    waiting = db.scalar(select(func.count()).select_from(HelpQuestion).where(HelpQuestion.user_id == ctx.user.id, HelpQuestion.answered_at.is_(None)))
    if waiting >= MAX_WAITING:
        fail(409, "too_many_questions")
    role = min((r.role for r in ctx.roles), key=ORDER.index)
    row = HelpQuestion(user_id=ctx.user.id, school_id=ctx.school_id, role=role, question=data.question)
    db.add(row)
    db.flush()
    # Isi pertanyaan tidak masuk log maupun email: bisa berisi data pribadi.
    audit(db, request, "ask_question", actor=ctx.user.id, target=row.id, school=ctx.school_id)
    for admin in db.scalars(select(User.id).join(UserRole, UserRole.user_id == User.id).where(UserRole.role == SA, User.status == "active")).unique():
        notify(db, admin, "asked", {}, key=f"asked:{row.id}", link="/qna?tab=questions")
    db.commit()
    return {"id": str(row.id)}


@router.post("/questions/{row_id}/answer", dependencies=SAVE)
def answer(row_id: uuid.UUID, data: HelpAnswer, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Menjawab, atau memperbaiki jawaban. Pemberitahuan ke penanya hanya sekali."""
    platform(db, request, ctx, "qna", "U", "answer_question", row_id)
    row = one(db, request, ctx, HelpQuestion, row_id, "answer_question")
    row.answer, row.answered_at, row.answered_by = data.answer, now(), ctx.user.id
    audit(db, request, "answer_question", actor=ctx.user.id, target=row.id, school=row.school_id)
    notify(db, row.user_id, "answered", {}, key=f"answered:{row.id}", link="/qna?tab=questions")
    db.commit()
    return {"ok": True}


@router.delete("/questions/{row_id}", status_code=204, dependencies=SAVE)
def delete_question(row_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Penanya boleh menarik pertanyaannya selama belum dijawab; Super Admin boleh menghapus semuanya."""
    row = db.get(HelpQuestion, row_id, with_for_update=True)
    if not row or row.user_id != ctx.user.id:
        platform(db, request, ctx, "qna", "D", "delete_question", row_id)
        row = one(db, request, ctx, HelpQuestion, row_id, "delete_question")
    elif row.answered_at and not ctx.has(SA):
        fail(409, "already_answered")
    audit(db, request, "delete_question", actor=ctx.user.id, target=row.id, school=row.school_id)
    db.delete(row)
    db.commit()
