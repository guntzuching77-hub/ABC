"""Siapa boleh memakai materi apa (MAT-06, BR-12): standar, berlisensi, milik sekolah, dan yang dibagikan."""
import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from . import clock
from .billing import license_overdue
from .models import ClassTeacher, SchoolClass
from .models_content import License, Material, MaterialShare, Product, ProductMaterial
from .rbac import Ctx, scope

SOURCES = ("standard", "licensed", "creator", "school", "shared")


def usable_materials(db: Session, school_id: uuid.UUID, level_ids: set[uuid.UUID] | None = None) -> dict[uuid.UUID, str]:
    """{materi: sumbernya} yang bisa dipakai sekolah ini hari ini.
    level_ids: batasi paket per jenjang ke jenjang ini (guru hanya melihat jenjang kelasnya)."""
    today = clock.today()
    ready = (Material.status == "active", Material.live_id.is_not(None))
    found: dict[uuid.UUID, str] = {}

    def add(source, query):
        for material_id in db.scalars(query):
            found.setdefault(material_id, source)

    running = (License.school_id == school_id, License.status == "active", License.started_on <= today,
               or_(License.contract_until.is_(None), License.contract_until >= today))
    add("standard", select(Material.id).where(Material.is_standard, *ready))
    add("school", select(Material.id).where(Material.school_id == school_id, *ready))
    if not license_overdue(db, school_id):
        query = (select(ProductMaterial.material_id).join(License, License.product_id == ProductMaterial.product_id)
                 .join(Product, Product.id == License.product_id).join(Material, Material.id == ProductMaterial.material_id)
                 .where(*running, *ready))
        if level_ids is not None:
            query = query.where(or_(Product.level_id.is_(None), Product.level_id.in_(level_ids)))
        add("licensed", query)
    add("creator", select(License.material_id).join(Material, Material.id == License.material_id).where(*running, *ready))
    add("shared", select(MaterialShare.material_id).join(Material, Material.id == MaterialShare.material_id)
        .where(MaterialShare.to_school_id == school_id, MaterialShare.status == "active", *ready))
    return found


def library(db: Session, ctx: Ctx) -> dict[uuid.UUID, str]:
    if not ctx.school_id or not any(ctx.has(r) for r in ("teacher", "school_admin", "principal")):
        return {}
    levels = None
    if not (ctx.has("school_admin") or ctx.has("principal")):
        levels = set(db.scalars(select(SchoolClass.level_id).join(ClassTeacher, ClassTeacher.class_id == SchoolClass.id)
                                .where(ClassTeacher.user_id == ctx.user.id, ClassTeacher.ended_at.is_(None),
                                       SchoolClass.school_id == ctx.school_id)))
    return usable_materials(db, ctx.school_id, levels)


def reviews(db: Session, ctx: Ctx, row: Material) -> bool:
    """Super Admin memeriksa materi platform dan Pembuat; kepala sekolah memeriksa materi sekolahnya."""
    if row.owner != "school":
        return ctx.has("super_admin")
    return row.school_id in (scope(db, ctx, "materials", "A") or set()) if not ctx.has("super_admin") else False


def manages(ctx: Ctx, row: Material) -> bool:
    """Boleh mengubah isi: pemiliknya. Guru hanya materi buatannya sendiri."""
    if row.owner == "platform":
        return ctx.has("super_admin")
    if row.owner == "creator":
        return ctx.has("material_creator") and row.creator_id == ctx.user.id
    return row.school_id == ctx.school_id and (ctx.has("school_admin") or (ctx.has("teacher") and row.author_id == ctx.user.id))


def share_party(db: Session, ctx: Ctx, row: Material) -> bool:
    """Yayasan (atau kepala sekolah berdiri sendiri) yang diminta menyetujui perlu melihat isinya dulu."""
    from .routers.shares import sides
    return any(sides(db, ctx, s) for s in db.scalars(select(MaterialShare).where(
        MaterialShare.material_id == row.id, MaterialShare.status.in_(("pending", "active")))))


def may_read(db: Session, ctx: Ctx, row: Material) -> bool:
    return manages(ctx, row) or reviews(db, ctx, row) or row.id in library(db, ctx) or share_party(db, ctx, row)
