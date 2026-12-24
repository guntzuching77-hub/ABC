"""MAT-02: kompetensi, subkompetensi, dan tujuan belajar. Semua pembuat materi dan soal boleh membaca."""
import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models_content import MaterialVersion, Objective, Question, Subcompetency
from ..rbac import Ctx, context, deny, scope
from ..schemas_content import NewObjective, NewSubcompetency, TagUpdate
from ..stamps import stamps
from .common import change, flush_or, one, platform

router = APIRouter(tags=["tags"])
SAVE = [Depends(require_csrf)]


def sub_json(db: Session, ctx: Ctx, row: Subcompetency):
    used = db.scalar(select(func.count()).select_from(Objective).where(Objective.subcompetency_id == row.id))
    return {"id": str(row.id), "code": row.code, "skill": row.skill, "name": row.name, "is_draft": row.is_draft,
            "status": row.status, "objectives": used, "in_use": used > 0, **stamps(db, ctx, row)}


def objective_used(db: Session, row_id) -> bool:
    return any(db.scalar(select(t.id).where(t.objective_id == row_id).limit(1)) for t in (MaterialVersion, Question))


def objective_json(db: Session, ctx: Ctx, row: Objective):
    parent = row.subcompetency
    return {"id": str(row.id), "code": row.code, "name": row.name, "is_draft": row.is_draft, "status": row.status,
            "subcompetency_id": str(parent.id), "subcompetency": parent.name, "skill": parent.skill,
            "usable": row.status == "active" and parent.status == "active", "in_use": objective_used(db, row.id),
            **stamps(db, ctx, row)}


def tag_json(row: Objective) -> dict:
    return {"objective_id": str(row.id), "objective": row.name, "subcompetency": row.subcompetency.name,
            "skill": row.subcompetency.skill, "tag_draft": row.is_draft or row.subcompetency.is_draft}


def usable_objective(db: Session, objective_id: uuid.UUID, keep=None) -> Objective:
    row = db.get(Objective, objective_id)
    if not row or (row.id != keep and (row.status != "active" or row.subcompetency.status != "active")):
        fail(422, "bad_objective")
    return row


def reader(db: Session, request: Request, ctx: Ctx, action: str):
    if scope(db, ctx, "materials", "C") is None and scope(db, ctx, "assessment", "R") is None \
            and scope(db, ctx, "materials", "A") is None:
        deny(db, request, ctx, action)


@router.get("/subcompetencies")
def list_subcompetencies(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    reader(db, request, ctx, "list_tags")
    return [sub_json(db, ctx, r) for r in db.scalars(select(Subcompetency).order_by(Subcompetency.code))]


@router.get("/objectives")
def list_objectives(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    reader(db, request, ctx, "list_tags")
    return [objective_json(db, ctx, r) for r in db.scalars(select(Objective).order_by(Objective.code))]


def next_code(db: Session, model, prefix: str) -> str:
    codes = db.scalars(select(model.code).where(model.code.startswith(prefix, autoescape=True)))
    numbers = [int(c.rsplit("-", 1)[1]) for c in codes if c.removeprefix(prefix).isdigit()]
    return f"{prefix}{max(numbers, default=0) + 1:02}"


@router.post("/subcompetencies", status_code=201, dependencies=SAVE)
def create_subcompetency(data: NewSubcompetency, request: Request, ctx: Ctx = Depends(context),
                         db: Session = Depends(get_db)):
    platform(db, request, ctx, "platform", "C", "create_tag")
    row = Subcompetency(skill=data.skill, name=data.name, code=next_code(db, Subcompetency, f"{data.skill[:3].upper()}-"))
    db.add(row)
    flush_or(db, "tag_exists")
    audit(db, request, "create_tag", actor=ctx.user.id, target=row.id, detail={"after": {"code": row.code, "tag": row.name}})
    db.commit()
    return sub_json(db, ctx, row)


@router.post("/objectives", status_code=201, dependencies=SAVE)
def create_objective(data: NewObjective, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "platform", "C", "create_tag")
    parent = db.get(Subcompetency, data.subcompetency_id)
    if not parent or parent.status != "active":
        fail(422, "bad_objective")
    row = Objective(subcompetency=parent, name=data.name, code=next_code(db, Objective, f"{parent.code}-"))
    db.add(row)
    flush_or(db, "tag_exists")
    audit(db, request, "create_tag", actor=ctx.user.id, target=row.id, detail={"after": {"code": row.code, "tag": row.name}})
    db.commit()
    return objective_json(db, ctx, row)


def update(db: Session, request: Request, ctx: Ctx, model, row_id, data: TagUpdate):
    platform(db, request, ctx, "platform", "U", "update_tag", row_id)
    row = one(db, request, ctx, model, row_id, "update_tag")
    if model is Subcompetency and data.name and len(data.name) > 120:
        fail(422, "invalid_input")
    change(db, request, ctx, row, data.model_dump(exclude_none=True), "update_tag")
    flush_or(db, "tag_exists")
    db.commit()
    return row


def delete(db: Session, request: Request, ctx: Ctx, model, row_id):
    platform(db, request, ctx, "platform", "D", "delete_tag", row_id)
    row = one(db, request, ctx, model, row_id, "delete_tag")
    audit(db, request, "delete_tag", actor=ctx.user.id, target=row.id, detail={"before": {"code": row.code}})
    db.delete(row)
    flush_or(db, "in_use")
    db.commit()


@router.patch("/subcompetencies/{row_id}", dependencies=SAVE)
def update_subcompetency(row_id: uuid.UUID, data: TagUpdate, request: Request, ctx: Ctx = Depends(context),
                         db: Session = Depends(get_db)):
    return sub_json(db, ctx, update(db, request, ctx, Subcompetency, row_id, data))


@router.patch("/objectives/{row_id}", dependencies=SAVE)
def update_objective(row_id: uuid.UUID, data: TagUpdate, request: Request, ctx: Ctx = Depends(context),
                     db: Session = Depends(get_db)):
    return objective_json(db, ctx, update(db, request, ctx, Objective, row_id, data))


@router.delete("/subcompetencies/{row_id}", status_code=204, dependencies=SAVE)
def delete_subcompetency(row_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    delete(db, request, ctx, Subcompetency, row_id)


@router.delete("/objectives/{row_id}", status_code=204, dependencies=SAVE)
def delete_objective(row_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    delete(db, request, ctx, Objective, row_id)
