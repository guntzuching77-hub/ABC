"""ORG-08: ringkasan dasar untuk Super Admin (semua) dan Foundation (sekolah di yayasannya)."""
from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import SCHOOL_ROLES, Foundation, School, SchoolClass, User, UserRole
from ..rbac import ALL, Ctx, context, deny, foundation_ids, foundation_schools

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard")
def dashboard(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Hanya angka, tanpa data pribadi. Orang dengan beberapa role dihitung satu kali di 'users'."""
    if ctx.has("super_admin"):
        reach = ALL
    elif ctx.has("foundation"):
        reach = foundation_schools(db, ctx)
    else:
        deny(db, request, ctx, "read_dashboard")

    def inside(column):
        return [] if reach == ALL else [column.in_(reach)]

    active = User.status == "active"
    people = select(UserRole.role, func.count(UserRole.user_id.distinct())).join(User, User.id == UserRole.user_id)
    by_role = dict(db.execute(people.where(active, *inside(UserRole.school_id)).group_by(UserRole.role)).all())
    everyone = select(func.count(UserRole.user_id.distinct())).join(User, User.id == UserRole.user_id)
    school_status = dict(db.execute(select(School.status, func.count()).where(*inside(School.id))
                                    .group_by(School.status)).all())
    foundations = select(Foundation.status, func.count()).group_by(Foundation.status)
    if reach != ALL:
        foundations = foundations.where(Foundation.id.in_(foundation_ids(ctx)))
    foundation_status = dict(db.execute(foundations).all())
    per_school: dict = {}
    for school_id, role, total in db.execute(
            select(UserRole.school_id, UserRole.role, func.count()).join(User, User.id == UserRole.user_id)
            .where(active, UserRole.school_id.is_not(None), *inside(UserRole.school_id))
            .group_by(UserRole.school_id, UserRole.role)):
        per_school.setdefault(school_id, {})[role] = total
    classes = dict(db.execute(select(SchoolClass.school_id, func.count()).where(*inside(SchoolClass.school_id))
                              .group_by(SchoolClass.school_id)).all())
    names = {f.id: f.name for f in db.scalars(select(Foundation))}
    schools = db.scalars(select(School).where(School.status == "active", *inside(School.id)).order_by(School.name))
    return {
        "foundations": foundation_status.get("active", 0), "foundations_inactive": foundation_status.get("inactive", 0),
        "schools": school_status.get("active", 0), "schools_inactive": school_status.get("inactive", 0),
        "users": db.scalar(everyone.where(active, *inside(UserRole.school_id))),
        "teachers": by_role.get("teacher", 0), "students": by_role.get("student", 0),
        "per_school": [{"id": str(s.id), "code": s.code, "name": s.name, "foundation": names.get(s.foundation_id),
                        "classes": classes.get(s.id, 0),
                        **{role: per_school.get(s.id, {}).get(role, 0) for role in SCHOOL_ROLES}} for s in schools]}
