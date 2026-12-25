"""MKT-02, MKT-03, MAT-01, MAT-04: menulis materi, mengajukan, memeriksa, dan menerbitkan.

Isi disimpan per versi. Versi lama tetap dipakai sampai versi baru terbit.
"""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from ..content import library, manages, may_read, reviews, studies
from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import now
from ..models_content import (CreatorProfile, License, Material, MaterialShare, MaterialVersion, MaterialView, Media,
                              Objective, ProductMaterial, Subcompetency)
from ..rbac import Ctx, context, deny, scope
from ..schemas_content import ApproveMaterial, MaterialData, MaterialFlags, RejectMaterial
from ..stamps import stamps
from .common import change, page_ok, school_names
from .fees import creators
from .learn import open_items, opened
from .settings import settings_of
from .tags import tag_json, usable_objective

router = APIRouter(prefix="/materials", tags=["materials"])
SAVE = [Depends(require_csrf)]
OPEN = ("draft", "submitted", "approved", "rejected")


def open_version(db: Session, row: Material) -> MaterialVersion | None:
    return db.scalar(select(MaterialVersion).where(MaterialVersion.material_id == row.id, MaterialVersion.status.in_(OPEN)))


def version_json(v: MaterialVersion, *, content: bool = False):
    result = {"id": str(v.id), "number": v.number, "status": v.status, "title": v.title, "summary": v.summary,
              "difficulty": v.difficulty, "price": v.price, "submitted_at": v.submitted_at, "reviewed_at": v.reviewed_at,
              "reject_reason": v.reject_reason, "published_at": v.published_at, **tag_json(v.objective)}
    return {**result, "content": v.content} if content else result


def used(db: Session, row: Material) -> bool:
    return bool(db.scalar(select(MaterialVersion.id).where(MaterialVersion.material_id == row.id,
                                                           MaterialVersion.published_at.is_not(None)).limit(1)))


def material_json(db: Session, ctx: Ctx, row: Material, draft: MaterialVersion | None):
    shown = draft or row.live
    owner = {"platform": "E-TALE", "school": school_names(db, [row.school_id]).get(row.school_id),
             "creator": creators(db, [row.creator_id]).get(row.creator_id, "–")}[row.owner]
    mine, checks = manages(ctx, row), reviews(db, ctx, row)
    state = draft.status if draft else "published"
    return {"id": str(row.id), "code": row.code, "name": shown.title, "owner": row.owner, "owner_name": owner,
            "active": row.status, "is_standard": row.is_standard, "is_promoted": row.is_promoted,
            "status": state, "has_live": row.live_id is not None, "skill": shown.objective.subcompetency.skill,
            "subcompetency": shown.objective.subcompetency.name, "difficulty": shown.difficulty, "price": shown.price,
            "version": shown.number, "reject_reason": draft.reject_reason if draft else None,
            "can_edit": mine and state not in ("submitted", "approved") and row.status == "active",
            "can_submit": mine and state in ("draft", "rejected"), "can_withdraw": mine and state == "submitted",
            "can_review": checks and state == "submitted", "can_publish": checks and state == "approved",
            "can_flag": mine or checks, "can_delete": mine and not used(db, row) and state != "submitted",
            **stamps(db, ctx, row)}


@router.get("")
def list_materials(request: Request, q: str = "", status: str = "", skill: str = "", owner: str = "",
                   active: Literal["active", "inactive", ""] = "active",
                   sort: Literal["code", "name", "updated"] = "updated", desc: bool = True, page: int = 1, size: int = 20,
                   ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Materi yang saya kelola atau periksa. Untuk materi yang bisa dipakai, lihat /library."""
    page_ok(page, size)
    draft = aliased(MaterialVersion)
    live = aliased(MaterialVersion)
    rules = []
    if ctx.has("super_admin"):  # draf Pembuat yang belum diajukan belum menjadi urusan pemeriksa
        rules.append((Material.owner == "platform")
                     | ((Material.owner == "creator") & (Material.live_id.is_not(None) | draft.status.in_(("submitted", "approved", "rejected")))))
    if ctx.has("material_creator"):
        rules.append(Material.creator_id == ctx.user.id)
    if ctx.has("school_admin") or ctx.has("principal"):
        rules.append(Material.school_id == ctx.school_id)
    elif ctx.has("teacher"):
        rules.append((Material.school_id == ctx.school_id) & (Material.author_id == ctx.user.id))
    if not rules:
        deny(db, request, ctx, "list_materials")
    where = [or_(*rules)]
    title = func.coalesce(draft.title, live.title)
    objective = func.coalesce(draft.objective_id, live.objective_id)
    if active:
        where.append(Material.status == active)
    if owner:
        where.append(Material.owner == owner)
    if status:
        where.append(func.coalesce(draft.status, "published") == status)
    if skill:
        where.append(Subcompetency.skill == skill)
    if q.strip():
        where.append(Material.code.icontains(q.strip(), autoescape=True) | title.icontains(q.strip(), autoescape=True))
    base = (select(Material, draft).outerjoin(draft, (draft.material_id == Material.id) & draft.status.in_(OPEN))
            .outerjoin(live, live.id == Material.live_id).join(Objective, Objective.id == objective)
            .join(Subcompetency, Subcompetency.id == Objective.subcompetency_id).where(*where))
    total = db.scalar(select(func.count()).select_from(base.with_only_columns(Material.id).subquery()))
    column = {"code": Material.code, "name": func.lower(title), "updated": Material.updated_at}[sort]
    rows = db.execute(base.order_by(column.desc() if desc else column, Material.code).limit(size).offset((page - 1) * size))
    return {"total": total, "page": page, "size": size, "items": [material_json(db, ctx, m, d) for m, d in rows],
            "can_create": owner_for(db, ctx) is not None}


def owner_for(db: Session, ctx: Ctx) -> dict | None:
    """Materi baru milik siapa: platform, Pembuat, atau sekolah (bila pengaturan mengizinkan)."""
    if ctx.has("super_admin"):
        return {"owner": "platform"}
    if ctx.has("material_creator"):
        return {"owner": "creator", "creator_id": ctx.user.id}
    if ctx.school_id in (scope(db, ctx, "materials", "C") or set()) and settings_of(db, ctx.school_id)["teacher_materials"]:
        return {"owner": "school", "school_id": ctx.school_id}
    return None


def one_material(db: Session, request: Request, ctx: Ctx, material_id: uuid.UUID, action: str, check) -> Material:
    row = db.get(Material, material_id, with_for_update=True)
    if not row or not check(row):
        deny(db, request, ctx, action, target=material_id)
    return row


def checked(db: Session, data: MaterialData, row: Material, keep=None) -> dict:
    """Isi siap disimpan: tag wajib, harga hanya untuk Pembuat, dan media harus milik materi ini."""
    usable_objective(db, data.objective_id, keep)
    if data.price and row.owner != "creator":
        fail(422, "price_not_allowed")
    blocks = [b.model_dump(mode="json", exclude_none=True) for b in data.content]
    wanted = {uuid.UUID(b["media_id"]): b["type"] for b in blocks if "media_id" in b}
    if wanted:
        found = dict(db.execute(select(Media.id, Media.kind).where(Media.material_id == row.id, Media.id.in_(wanted))).all())
        if any(found.get(i) != kind for i, kind in wanted.items()):
            fail(422, "bad_media_ref")
    return {"title": data.title, "summary": data.summary, "objective_id": data.objective_id,
            "difficulty": data.difficulty, "price": data.price, "content": blocks}


def detail(db: Session, ctx: Ctx, row: Material):
    """Pemakai biasa hanya melihat versi yang terbit; pemilik dan pemeriksa juga melihat draf dan riwayat."""
    inside = manages(ctx, row) or reviews(db, ctx, row)
    draft = open_version(db, row) if inside else None
    if draft and draft.status == "draft" and not manages(ctx, row):
        draft = None
    shown = draft or row.live
    if not shown:
        shown = open_version(db, row)
    history = db.scalars(select(MaterialVersion).where(MaterialVersion.material_id == row.id)
                         .order_by(MaterialVersion.number.desc())) if inside else []
    media = db.scalars(select(Media).where(Media.material_id == row.id))
    return {**material_json(db, ctx, row, draft), "shown": version_json(shown, content=True),
            "history": [version_json(v) for v in history],
            "media": {str(m.id): {"kind": m.kind, "status": m.status, "size": m.size, "low_size": m.low_size,
                                  "seconds": m.seconds} for m in media}}


@router.get("/{material_id}")
def read_material(material_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = db.get(Material, material_id)
    if not row or not may_read(db, ctx, row) or (not row.live_id and not (manages(ctx, row) or reviews(db, ctx, row))):
        deny(db, request, ctx, "open_material", target=material_id)
    in_library = row.id in library(db, ctx)
    study = studies(db, ctx, row.id)
    if study:
        opened(db, ctx, row.id)
    if in_library or study:  # dipakai: dicatat (PRD 6.2), dan menjadi syarat memberi rating
        view = db.get(MaterialView, (row.id, ctx.user.id))
        if view:
            view.last_at = now()
        else:
            db.add(MaterialView(material_id=row.id, user_id=ctx.user.id))
        audit(db, request, "open_material", actor=ctx.user.id, target=row.id, school=ctx.school_id)
        db.commit()
    return {**detail(db, ctx, row), "in_library": in_library,
            "study": {"open": bool(open_items(db, ctx, row.id))} if study else None}


@router.post("", status_code=201, dependencies=SAVE)
def create_material(data: MaterialData, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    owner = owner_for(db, ctx)
    if not owner:
        deny(db, request, ctx, "create_material")
    row = Material(author_id=ctx.user.id, **owner)
    values = checked(db, data, row) if not data.content else None
    if values is None:  # media diunggah setelah materinya ada, jadi isi awal hanya boleh teks
        if any(b.type not in ("heading", "text") for b in data.content):
            fail(422, "bad_media_ref")
        values = checked(db, data, row)
    db.add(row)
    db.flush()
    db.add(MaterialVersion(material_id=row.id, number=1, **values))
    audit(db, request, "create_material", actor=ctx.user.id, target=row.id, school=row.school_id,
          detail={"after": {"code": row.code, "title": data.title}})
    db.commit()
    return detail(db, ctx, row)


@router.patch("/{material_id}", dependencies=SAVE)
def update_material(material_id: uuid.UUID, data: MaterialData, request: Request, ctx: Ctx = Depends(context),
                    db: Session = Depends(get_db)):
    """Mengubah materi yang sudah terbit membuat versi baru; versi terbit tidak berubah."""
    row = one_material(db, request, ctx, material_id, "update_material", lambda r: manages(ctx, r))
    if row.status != "active":
        fail(409, "material_inactive")
    draft = open_version(db, row)
    if draft and draft.status in ("submitted", "approved"):
        fail(409, "under_review")
    values = checked(db, data, row, keep=(draft or row.live).objective_id)
    if draft:
        changed = [k for k, v in values.items() if getattr(draft, k) != v]
        for key in changed:
            setattr(draft, key, values[key])
    else:
        changed = [k for k, v in values.items() if getattr(row.live, k) != v]
        if changed:
            last = db.scalar(select(func.max(MaterialVersion.number)).where(MaterialVersion.material_id == row.id))
            draft = MaterialVersion(material_id=row.id, number=last + 1, **values)
            db.add(draft)
    if changed:
        row.updated_at, row.updated_by = now(), ctx.user.id
        audit(db, request, "update_material", actor=ctx.user.id, target=row.id, school=row.school_id,
              detail={"after": {"version": draft.number, "fields": ", ".join(changed)}})
    db.commit()
    return detail(db, ctx, row)


def move(db: Session, request: Request, ctx: Ctx, material_id: uuid.UUID, action: str, check, sources: tuple):
    row = one_material(db, request, ctx, material_id, action, check)
    draft = open_version(db, row)
    if not draft or draft.status not in sources:
        fail(409, "wrong_status")
    return row, draft


def record(db: Session, request: Request, ctx: Ctx, row: Material, draft: MaterialVersion, action: str, before: str, **extra):
    row.updated_at, row.updated_by = now(), ctx.user.id
    audit(db, request, action, actor=ctx.user.id, target=row.id, school=row.school_id,
          detail={"before": {"status": before}, "after": {"version": draft.number, "status": draft.status, **extra}})
    db.commit()
    return detail(db, ctx, row)


@router.post("/{material_id}/submit", dependencies=SAVE)
def submit(material_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row, draft = move(db, request, ctx, material_id, "submit_material", lambda r: manages(ctx, r), ("draft", "rejected"))
    if row.owner == "creator":
        profile = db.get(CreatorProfile, row.creator_id)
        if not profile or profile.status != "approved":
            fail(409, "creator_not_approved")
    if row.owner == "school" and not settings_of(db, row.school_id)["teacher_materials"]:
        fail(409, "school_materials_off")
    if not draft.content:
        fail(422, "empty_material")
    media = [uuid.UUID(b["media_id"]) for b in draft.content if "media_id" in b]
    if media and db.scalar(select(func.count()).select_from(Media).where(Media.id.in_(media), Media.status != "ready")):
        fail(409, "media_not_ready")
    before, draft.status = draft.status, "submitted"
    draft.submitted_at, draft.reject_reason = now(), None
    return record(db, request, ctx, row, draft, "submit_material", before, price=draft.price)


@router.post("/{material_id}/withdraw", dependencies=SAVE)
def withdraw(material_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row, draft = move(db, request, ctx, material_id, "withdraw_material", lambda r: manages(ctx, r), ("submitted",))
    draft.status = "draft"
    return record(db, request, ctx, row, draft, "withdraw_material", "submitted")


def publish_version(db: Session, row: Material, draft: MaterialVersion):
    if row.live:
        row.live.status, row.live.archived_at = "archived", now()
    draft.status, draft.published_at = "published", now()
    db.flush()
    row.live_id = draft.id
    db.flush()
    db.refresh(row)


@router.post("/{material_id}/approve", dependencies=SAVE)
def approve(material_id: uuid.UUID, data: ApproveMaterial, request: Request, ctx: Ctx = Depends(context),
            db: Session = Depends(get_db)):
    row, draft = move(db, request, ctx, material_id, "approve_material", lambda r: reviews(db, ctx, r), ("submitted",))
    draft.status, draft.reviewed_at, draft.reviewed_by = "approved", now(), ctx.user.id
    if data.publish:
        publish_version(db, row, draft)
    return record(db, request, ctx, row, draft, "approve_material", "submitted", price=draft.price)


@router.post("/{material_id}/publish", dependencies=SAVE)
def publish(material_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row, draft = move(db, request, ctx, material_id, "publish_material", lambda r: reviews(db, ctx, r), ("approved",))
    publish_version(db, row, draft)
    return record(db, request, ctx, row, draft, "publish_material", "approved", price=draft.price)


@router.post("/{material_id}/reject", dependencies=SAVE)
def reject(material_id: uuid.UUID, data: RejectMaterial, request: Request, ctx: Ctx = Depends(context),
           db: Session = Depends(get_db)):
    row, draft = move(db, request, ctx, material_id, "reject_material", lambda r: reviews(db, ctx, r), ("submitted", "approved"))
    before, draft.status = draft.status, "rejected"
    draft.reviewed_at, draft.reviewed_by, draft.reject_reason = now(), ctx.user.id, data.reason
    return record(db, request, ctx, row, draft, "reject_material", before, reason=data.reason)


@router.post("/{material_id}/flags", dependencies=SAVE)
def flags(material_id: uuid.UUID, data: MaterialFlags, request: Request, ctx: Ctx = Depends(context),
          db: Session = Depends(get_db)):
    """Aktif/nonaktif oleh pemilik atau pemeriksa. Standar dan promosi hanya oleh Super Admin."""
    row = one_material(db, request, ctx, material_id, "flag_material", lambda r: manages(ctx, r) or reviews(db, ctx, r))
    values = data.model_dump(exclude_none=True)
    if ("is_standard" in values or "is_promoted" in values) and not ctx.has("super_admin"):
        deny(db, request, ctx, "flag_material", target=material_id)
    if values.get("is_standard") and row.owner != "platform":
        fail(422, "standard_platform_only")
    change(db, request, ctx, row, values, "flag_material", school=row.school_id)
    db.commit()
    return detail(db, ctx, row)


@router.delete("/{material_id}", status_code=204, dependencies=SAVE)
def delete_material(material_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Hanya yang belum pernah terbit. Selain itu: nonaktifkan."""
    row = one_material(db, request, ctx, material_id, "delete_material", lambda r: manages(ctx, r))
    draft = open_version(db, row)
    if used(db, row) or (draft and draft.status == "submitted") or any(
            db.scalar(select(t.material_id).where(t.material_id == row.id).limit(1)) for t in (License, ProductMaterial, MaterialShare)):
        fail(409, "in_use")
    audit(db, request, "delete_material", actor=ctx.user.id, target=row.id, school=row.school_id,
          detail={"before": {"code": row.code, "title": draft.title if draft else ""}})
    db.delete(row)
    db.commit()
