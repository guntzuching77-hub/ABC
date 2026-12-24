"""MKT-04 sampai MKT-06: produk, katalog, lisensi, dan rating."""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import clock
from ..billing import covering, license_overdue
from ..content import library
from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import EducationLevel, School, SchoolClass, now
from ..models_content import (License, LicenseClass, Material, MaterialRating, MaterialVersion, MaterialView, Product,
                              ProductMaterial)
from ..rbac import ALL, Ctx, context, deny, scope
from ..schemas_billing import ReasonInput, StatusInput
from ..schemas_content import NewLicense, NewProduct, ProductData, Rating
from ..stamps import stamps
from .common import change, flush_or, need, one, page_ok, plain, platform, school_names
from .fees import creators

router = APIRouter(tags=["shop"])
SAVE = [Depends(require_csrf)]


def ratings(db: Session, ids) -> dict:
    """{materi: (rata-rata, jumlah)}"""
    rows = db.execute(select(MaterialRating.material_id, func.avg(MaterialRating.stars), func.count())
                      .where(MaterialRating.material_id.in_(ids)).group_by(MaterialRating.material_id))
    return {i: {"stars": round(float(avg), 1), "votes": n} for i, avg, n in rows}


def materials_of(db: Session, product_ids) -> dict:
    result: dict = {}
    rows = db.execute(select(ProductMaterial.product_id, Material.id, Material.code, MaterialVersion.title, Material.status)
                      .join(Material, Material.id == ProductMaterial.material_id)
                      .join(MaterialVersion, MaterialVersion.id == Material.live_id)
                      .where(ProductMaterial.product_id.in_(product_ids)).order_by(Material.code))
    for product_id, material_id, code, title, status in rows:
        result.setdefault(product_id, []).append({"id": str(material_id), "code": code, "name": title, "status": status})
    return result


# --- Produk (Super Admin) ---
def product_json(db: Session, ctx: Ctx, row: Product, materials: dict, *, full: bool = True):
    level = db.get(EducationLevel, row.level_id) if row.level_id else None
    result = {"id": str(row.id), "code": row.code, "name": row.name, "description": row.description, "model": row.model,
              "level_id": str(row.level_id) if row.level_id else None, "level": level.code if level else None,
              "price": row.price, "per_user": row.per_user, "is_promoted": row.is_promoted, "status": row.status,
              "materials": materials.get(row.id, [])}
    if full:
        used = db.scalar(select(func.count()).select_from(License).where(License.product_id == row.id))
        result |= {"in_use": used > 0, "schools": db.scalar(select(func.count(License.school_id.distinct())).where(
            License.product_id == row.id, License.status == "active")), **stamps(db, ctx, row)}
    return result


@router.get("/products")
def list_products(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "platform", "R", "list_products")
    rows = list(db.scalars(select(Product).order_by(Product.code)))
    materials = materials_of(db, [r.id for r in rows])
    return [product_json(db, ctx, r, materials) for r in rows]


def set_materials(db: Session, row: Product, ids: list[uuid.UUID]) -> bool:
    """Isi produk hanya materi platform yang sudah terbit. Materi Pembuat dibayar per siswa, bukan lewat produk."""
    wanted = set(ids)
    old = set(db.scalars(select(ProductMaterial.material_id).where(ProductMaterial.product_id == row.id)))
    found = set(db.scalars(select(Material.id).where(Material.id.in_(wanted - old), Material.owner == "platform",
                                                     Material.live_id.is_not(None), Material.status == "active")))
    if found != wanted - old:
        fail(422, "bad_material")
    db.execute(delete(ProductMaterial).where(ProductMaterial.product_id == row.id,
                                             ProductMaterial.material_id.in_(old - wanted)))
    db.add_all(ProductMaterial(product_id=row.id, material_id=i) for i in wanted - old)
    db.flush()
    return wanted != old


@router.post("/products", status_code=201, dependencies=SAVE)
def create_product(data: NewProduct, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "platform", "C", "create_product")
    if data.level_id:
        level = db.get(EducationLevel, data.level_id)
        if not level or level.status != "active":
            fail(422, "bad_level")
    values = data.model_dump(exclude={"material_ids"})
    row = Product(**values)
    db.add(row)
    flush_or(db, "code_taken")
    set_materials(db, row, data.material_ids)
    audit(db, request, "create_product", actor=ctx.user.id, target=row.id, detail={"after": plain(values)})
    db.commit()
    return product_json(db, ctx, row, materials_of(db, [row.id]))


@router.patch("/products/{product_id}", dependencies=SAVE)
def update_product(product_id: uuid.UUID, data: ProductData, request: Request, ctx: Ctx = Depends(context),
                   db: Session = Depends(get_db)):
    """Harga baru hanya untuk lisensi baru; yang sudah berjalan memakai harga saat disetujui."""
    platform(db, request, ctx, "platform", "U", "update_product", product_id)
    row = one(db, request, ctx, Product, product_id, "update_product")
    if data.per_user and row.model != "monthly":
        fail(422, "invalid_input")
    values = data.model_dump(exclude={"material_ids"})
    if data.per_user != row.per_user and db.scalar(select(License.id).where(
            License.product_id == row.id, License.status.in_(("pending", "active"))).limit(1)):
        fail(409, "in_use")
    change(db, request, ctx, row, values, "update_product")
    if set_materials(db, row, data.material_ids):
        audit(db, request, "update_product", actor=ctx.user.id, target=row.id,
              detail={"after": {"materials": len(set(data.material_ids))}})
    db.commit()
    return product_json(db, ctx, row, materials_of(db, [row.id]))


@router.post("/products/{product_id}/status", dependencies=SAVE)
def product_status(product_id: uuid.UUID, data: StatusInput, request: Request, ctx: Ctx = Depends(context),
                   db: Session = Depends(get_db)):
    """Nonaktif = tidak dijual lagi. Lisensi yang sudah berjalan tetap berlaku."""
    platform(db, request, ctx, "platform", "U", "update_product", product_id)
    row = one(db, request, ctx, Product, product_id, "update_product")
    change(db, request, ctx, row, data.model_dump(), "update_product")
    db.commit()
    return product_json(db, ctx, row, materials_of(db, [row.id]))


@router.delete("/products/{product_id}", status_code=204, dependencies=SAVE)
def delete_product(product_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "platform", "D", "delete_product", product_id)
    row = one(db, request, ctx, Product, product_id, "delete_product")
    audit(db, request, "delete_product", actor=ctx.user.id, target=row.id, detail={"before": {"code": row.code}})
    db.delete(row)
    flush_or(db, "in_use")
    db.commit()


# --- Katalog ---
@router.get("/catalog")
def catalog(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Produk platform dan materi Pembuat yang bisa dipilih. Yang dipromosikan selalu di atas."""
    if scope(db, ctx, "purchase", "R") is None and scope(db, ctx, "purchase", "A") is None \
            and not ctx.has("super_admin") and not ctx.has("material_creator"):
        deny(db, request, ctx, "read_catalog")
    products = list(db.scalars(select(Product).where(Product.status == "active").order_by(Product.is_promoted.desc(), Product.name)))
    inside = materials_of(db, [p.id for p in products])
    rows = db.execute(select(Material, MaterialVersion).join(MaterialVersion, MaterialVersion.id == Material.live_id)
                      .where(Material.owner == "creator", Material.status == "active")
                      .order_by(Material.is_promoted.desc(), MaterialVersion.title)).all()
    names, stars = creators(db, {m.creator_id for m, _ in rows}), ratings(db, [m.id for m, _ in rows])
    mine = {}
    if ctx.school_id:
        for item in db.scalars(select(License).where(License.school_id == ctx.school_id, License.status.in_(("pending", "active")))):
            mine[item.product_id or item.material_id] = item.status
    return {
        "can_request": ctx.school_id in (scope(db, ctx, "purchase", "C") or set()) if not ctx.has("super_admin") else False,
        "products": [{**product_json(db, ctx, p, inside, full=False), "license": mine.get(p.id)} for p in products],
        "materials": [{"id": str(m.id), "code": m.code, "name": v.title, "summary": v.summary, "price": v.price,
                       "creator": names.get(m.creator_id, "–"), "skill": v.objective.subcompetency.skill,
                       "subcompetency": v.objective.subcompetency.name, "difficulty": v.difficulty,
                       "is_promoted": m.is_promoted, "license": mine.get(m.id),
                       **stars.get(m.id, {"stars": None, "votes": 0})} for m, v in rows]}


# --- Lisensi ---
def license_rows(db: Session, ctx: Ctx, rows: list[License]):
    schools = school_names(db, {r.school_id for r in rows})
    approve = scope(db, ctx, "purchase", "A")
    remove = scope(db, ctx, "purchase", "D")
    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_({r.product_id for r in rows if r.product_id})))}
    materials = {m.id: (m, v) for m, v in db.execute(
        select(Material, MaterialVersion).join(MaterialVersion, MaterialVersion.id == Material.live_id)
        .where(Material.id.in_({r.material_id for r in rows if r.material_id})))}
    names = creators(db, {m.creator_id for m, _ in materials.values()})
    late = {s for s in schools if license_overdue(db, s)}
    today, result = clock.today(), []
    for r in rows:
        product, (material, version) = products.get(r.product_id), materials.get(r.material_id, (None, None))
        classes = db.execute(select(SchoolClass.id, SchoolClass.name).join(LicenseClass, LicenseClass.class_id == SchoolClass.id)
                             .where(LicenseClass.license_id == r.id).order_by(SchoolClass.name)).all()
        status = "expired" if r.status == "active" and r.contract_until and r.contract_until < today else r.status
        if status == "active" and product and r.school_id in late:
            status = "stopped"
        result.append({
            "id": str(r.id), "code": r.code, "school_id": str(r.school_id), "school": schools.get(r.school_id),
            "kind": "product" if product else "material", "name": product.name if product else version.title,
            "model": product.model if product else "creator", "per_user": product.per_user if product else True,
            "creator": names.get(material.creator_id) if material else None,
            "price": (r.price if r.status != "pending" else product.price) if product else version.price,
            "status": status, "note": r.note, "reject_reason": r.reject_reason, "started_on": r.started_on,
            "ended_on": r.ended_on, "contract_until": r.contract_until, "classes": [n for _, n in classes],
            "can_decide": r.status == "pending" and approve is not None and approve != ALL and r.school_id in approve,
            "can_end": r.status in ("pending", "active") and (ctx.has("super_admin") or r.school_id in (remove or set())),
            **stamps(db, ctx, r)})
    return result


@router.get("/licenses")
def list_licenses(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    query = select(License).order_by(License.created_at.desc())
    if not ctx.has("super_admin"):
        schools = (scope(db, ctx, "purchase", "R") or set()) | (scope(db, ctx, "purchase", "A") or set())
        if scope(db, ctx, "purchase", "R") is None and scope(db, ctx, "purchase", "A") is None:
            deny(db, request, ctx, "list_licenses")
        query = query.where(License.school_id.in_(schools))
    return license_rows(db, ctx, list(db.scalars(query)))


def billable(db: Session, school_id: uuid.UUID, version: MaterialVersion):
    """Materi Pembuat berbayar ditagih lewat tagihan siswa, jadi sekolah harus memakai cara itu."""
    sub = covering(db, db.get(School, school_id))
    if version.price and (not sub or sub.students_paid_by != "parent"):
        fail(409, "student_fees_off")


@router.post("/licenses", status_code=201, dependencies=SAVE)
def request_license(data: NewLicense, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    schools = need(db, request, ctx, "purchase", "C", "request_license")
    if ctx.school_id not in schools:
        deny(db, request, ctx, "request_license")
    if data.contract_until and data.contract_until <= clock.today():
        fail(422, "past_date")
    if data.product_id:
        product = db.get(Product, data.product_id)
        if not product or product.status != "active":
            fail(422, "bad_product")
    else:
        material = db.get(Material, data.material_id)
        if not material or material.owner != "creator" or material.status != "active" or not material.live_id:
            fail(422, "bad_material")
        billable(db, ctx.school_id, material.live)
        wanted = set(data.class_ids)
        if set(db.scalars(select(SchoolClass.id).where(SchoolClass.id.in_(wanted), SchoolClass.school_id == ctx.school_id))) != wanted:
            fail(422, "bad_class")
    values = data.model_dump(exclude={"class_ids"})
    row = License(school_id=ctx.school_id, **values)
    db.add(row)
    flush_or(db, "license_exists")
    db.add_all(LicenseClass(license_id=row.id, class_id=i) for i in set(data.class_ids))
    audit(db, request, "request_license", actor=ctx.user.id, target=row.id, school=row.school_id,
          detail={"after": plain({"code": row.code, **values})})
    db.commit()
    return license_rows(db, ctx, [row])[0]


def pending(db: Session, request: Request, ctx: Ctx, license_id: uuid.UUID, action: str) -> License:
    schools = need(db, request, ctx, "purchase", "A", action, license_id)
    row = db.get(License, license_id, with_for_update=True)
    if not row or row.school_id not in schools:
        deny(db, request, ctx, action, target=license_id)
    if row.status != "pending":
        fail(409, "already_decided")
    return row


@router.post("/licenses/{license_id}/approve", dependencies=SAVE)
def approve_license(license_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    row = pending(db, request, ctx, license_id, "approve_license")
    if row.product_id:
        product = db.get(Product, row.product_id)
        if product.status != "active":
            fail(409, "bad_product")
        price = product.price
    else:
        material = db.get(Material, row.material_id)
        if material.status != "active" or not material.live_id:
            fail(409, "bad_material")
        billable(db, row.school_id, material.live)
        price = material.live.price
    change(db, request, ctx, row, {"status": "active", "price": price, "started_on": clock.today(),
                                   "decided_by": ctx.user.id}, "approve_license", school=row.school_id)
    db.commit()
    return license_rows(db, ctx, [row])[0]


@router.post("/licenses/{license_id}/reject", dependencies=SAVE)
def reject_license(license_id: uuid.UUID, data: ReasonInput, request: Request, ctx: Ctx = Depends(context),
                   db: Session = Depends(get_db)):
    row = pending(db, request, ctx, license_id, "reject_license")
    change(db, request, ctx, row, {"status": "rejected", "reject_reason": data.reason.strip(), "decided_by": ctx.user.id},
           "reject_license", school=row.school_id)
    db.commit()
    return license_rows(db, ctx, [row])[0]


@router.post("/licenses/{license_id}/end", dependencies=SAVE)
def end_license(license_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Berhenti hari ini; hari ini masih ditagih. Selama kontrak berjalan, hanya Super Admin yang bisa menghentikan."""
    row = db.get(License, license_id, with_for_update=True)
    if not row or not (ctx.has("super_admin") or row.school_id in (scope(db, ctx, "purchase", "D") or set())):
        deny(db, request, ctx, "end_license", target=license_id)
    if row.status not in ("pending", "active"):
        fail(409, "already_decided")
    today = clock.today()
    if row.status == "active" and row.contract_until and row.contract_until >= today and not ctx.has("super_admin"):
        fail(409, "contract_running")
    last = min(today, row.contract_until) if row.contract_until else today
    change(db, request, ctx, row, {"status": "ended", "ended_on": last if row.started_on else None}, "end_license",
           school=row.school_id)
    db.commit()
    return license_rows(db, ctx, [row])[0]


# --- Perpustakaan (MAT-06) dan rating (MKT-06) ---
@router.get("/library")
def read_library(request: Request, q: str = "", skill: str = "", source: str = "", difficulty: int | None = None,
                 sort: Literal["name", "stars", "new"] = "name", page: int = 1, size: int = 20,
                 ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    page_ok(page, size)
    if not any(ctx.has(r) for r in ("teacher", "school_admin", "principal")):
        deny(db, request, ctx, "read_library")
    sources = library(db, ctx)
    rows = db.execute(select(Material, MaterialVersion).join(MaterialVersion, MaterialVersion.id == Material.live_id)
                      .where(Material.id.in_(sources))).all()
    stars = ratings(db, list(sources))
    wanted = q.strip().lower()
    rows = [(m, v) for m, v in rows if (not wanted or wanted in v.title.lower() or wanted in m.code.lower())
            and (not skill or v.objective.subcompetency.skill == skill) and (not source or sources[m.id] == source)
            and (not difficulty or v.difficulty == difficulty)]
    key = {"name": lambda x: x[1].title.lower(), "new": lambda x: -x[1].published_at.timestamp(),
           "stars": lambda x: (-(stars.get(x[0].id, {}).get("stars") or 0), x[1].title.lower())}[sort]
    rows.sort(key=lambda x: (key(x), x[0].code))
    shown = rows[(page - 1) * size:page * size]
    names, people = school_names(db, {m.school_id for m, _ in shown}), creators(db, {m.creator_id for m, _ in shown})
    mine = dict(db.execute(select(MaterialRating.material_id, MaterialRating.stars).where(
        MaterialRating.user_id == ctx.user.id, MaterialRating.material_id.in_([m.id for m, _ in shown]))).all())
    return {"total": len(rows), "page": page, "size": size, "items": [
        {"id": str(m.id), "code": m.code, "name": v.title, "summary": v.summary, "source": sources[m.id],
         "owner_name": names.get(m.school_id) or people.get(m.creator_id) or "E-TALE", "difficulty": v.difficulty,
         "skill": v.objective.subcompetency.skill, "subcompetency": v.objective.subcompetency.name,
         "published_at": v.published_at, "my_stars": mine.get(m.id), **stars.get(m.id, {"stars": None, "votes": 0})}
        for m, v in shown]}


@router.post("/materials/{material_id}/rating", dependencies=SAVE)
def rate(material_id: uuid.UUID, data: Rating, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Satu rating per orang, hanya untuk yang pernah membuka materinya; memberi lagi = mengganti."""
    if material_id not in library(db, ctx):
        deny(db, request, ctx, "rate_material", target=material_id)
    material = db.get(Material, material_id)
    if material.author_id == ctx.user.id:
        fail(409, "own_material")
    if not db.get(MaterialView, (material_id, ctx.user.id)):
        fail(409, "not_used_yet")
    row = db.get(MaterialRating, (material_id, ctx.user.id), with_for_update=True)
    if row:
        row.stars, row.at = data.stars, now()
    else:
        db.add(MaterialRating(material_id=material_id, user_id=ctx.user.id, stars=data.stars))
    flush_or(db, "try_again")
    audit(db, request, "rate_material", actor=ctx.user.id, target=material_id, school=ctx.school_id,
          detail={"after": {"stars": data.stars}})
    db.commit()
    return {"my_stars": data.stars, **ratings(db, [material_id])[material_id]}
