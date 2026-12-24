"""ORG-05: identitas sekolah untuk halaman masuk (lewat subdomain) dan untuk pengguna yang sudah masuk."""
from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import fail
from ..models import School
from ..rbac import Ctx, context_any, usable_school

router = APIRouter(tags=["branding"])


def brand(school: School) -> dict:
    """Hanya yang memang tampil di depan umum."""
    return {"school_id": str(school.id), "name": school.name, "color": school.color,
            "has_logo": school.logo_type is not None, "version": school.updated_at}


def public_school(db: Session, subdomain: str) -> School:
    row = db.scalar(select(School).where(School.subdomain == subdomain.lower()))
    if not row or not usable_school(db, row.id):
        fail(404, "no_school")
    return row


def logo_of(school: School) -> Response:
    if not school.logo_type:
        fail(404, "no_logo")
    return Response(school.logo, media_type=school.logo_type)


@router.get("/branding/{subdomain}")
def by_subdomain(subdomain: str, db: Session = Depends(get_db)):
    return brand(public_school(db, subdomain))


@router.get("/branding/{subdomain}/logo")
def logo_by_subdomain(subdomain: str, db: Session = Depends(get_db)):
    return logo_of(public_school(db, subdomain))


@router.get("/my-school")
def my_school(ctx: Ctx = Depends(context_any), db: Session = Depends(get_db)):
    """Sekolah aktif pengguna, apa pun rolenya. null untuk Super Admin dan yayasan."""
    return brand(db.get(School, ctx.school_id)) if ctx.school_id else None


@router.get("/my-school/logo")
def my_logo(ctx: Ctx = Depends(context_any), db: Session = Depends(get_db)):
    if not ctx.school_id:
        fail(404, "no_logo")
    return logo_of(db.get(School, ctx.school_id))
