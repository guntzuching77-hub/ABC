"""USR-01..04, 06..08 dan SEC-03/04: akun, role, orang tua, import, pindah sekolah, persetujuan.
Akun yang sudah dipakai tidak dihapus, hanya dinonaktifkan."""
import io
import secrets
import uuid
import zipfile

from fastapi import APIRouter, Depends, Request, UploadFile
from openpyxl import load_workbook
from sqlalchemy import String, cast, func, select
from sqlalchemy.orm import Session

from .. import security
from ..db import get_db
from ..deps import audit, fail, require_csrf, revoke_sessions
from ..models import (ClassStudent, ClassTeacher, Consent, Foundation, ParentChild, School, SchoolClass, User, UserRole,
                      now, touch, SCHOOL_ROLES)
from ..rbac import ALL, Ctx, context, deny, scope, usable_foundation, usable_school
from ..schemas import ConsentInput, Link, NewUser, RoleGrant, Transfer, UserUpdate
from ..stamps import stamps
from ..usage import used_users
from ..users import grantable

router = APIRouter(tags=["users"])

MANAGERS = ("super_admin", "foundation", "principal", "school_admin")
MAX_IMPORT_BYTES, MAX_IMPORT_ROWS = 1_000_000, 500


def masked(ctx: Ctx, user: User) -> bool:
    """SEC-03: Super Admin tidak melihat data pribadi orang lain."""
    return ctx.has("super_admin") and user.id != ctx.user.id


def alias(user_id: uuid.UUID) -> str:
    return f"User-{str(user_id)[:8]}"


def display(ctx: Ctx, user: User) -> str:
    return alias(user.id) if masked(ctx, user) else user.name


def user_json(db: Session, ctx: Ctx, user: User):
    hide = masked(ctx, user)
    return {"id": str(user.id), "code": user.code, **stamps(db, ctx, user), "name": display(ctx, user), "email": None if hide else user.email,
            "phone": None if hide else user.phone, "status": user.status,
            "roles": [{"role": r.role, "school_id": str(r.school_id) if r.school_id else None,
                       "limits": r.limits.split(",") if r.limits else None} for r in user.roles]}


def viewer_scope(db: Session, request: Request, ctx: Ctx, action: str):
    schools = scope(db, ctx, "users", "R")
    if schools is None or not any(ctx.has(r) for r in MANAGERS):
        deny(db, request, ctx, action)
    return schools


def visible(db: Session, request: Request, ctx: Ctx, user_id: uuid.UUID, action: str) -> User:
    schools = viewer_scope(db, request, ctx, action)
    user = db.get(User, user_id, with_for_update=True)
    if not user or (schools != ALL and not any(r.school_id in schools for r in user.roles)):
        deny(db, request, ctx, action, target=user_id)
    return user


def manageable(db: Session, request: Request, ctx: Ctx, user_id: uuid.UUID, action: str, letter: str = "U") -> User:
    """Boleh mengubah hanya bila SEMUA role dan sekolah target ada di bawah kewenangan kita."""
    schools = scope(db, ctx, "users", letter)
    user = db.get(User, user_id, with_for_update=True) if schools is not None else None
    ok = bool(user) and user.id != ctx.user.id and not user.has_role("super_admin")
    if ok and schools != ALL:
        roles = grantable(ctx, letter)
        ok = bool(user.roles) and all(r.role in roles and r.school_id in schools for r in user.roles)
    if not ok:
        deny(db, request, ctx, action, target=user_id)
    return user


def check_grant(db: Session, request: Request, ctx: Ctx, data: RoleGrant) -> dict:
    """Pastikan pemberi boleh memberikan role ini; tidak ada yang bisa memberi melebihi haknya."""
    schools = scope(db, ctx, "users", "C")
    if schools is None or data.role not in grantable(ctx, "C"):
        deny(db, request, ctx, "grant_role")
    values = {"role": data.role, "school_id": None, "foundation_id": None, "limits": None}
    if data.role in SCHOOL_ROLES:
        if not data.school_id or not db.get(School, data.school_id):
            fail(422, "school_required")
        if schools != ALL and data.school_id not in schools:
            deny(db, request, ctx, "grant_role", target=data.school_id)
        if not usable_school(db, data.school_id):
            fail(422, "inactive_org")
        values["school_id"] = data.school_id
    elif data.role == "foundation":
        if not data.foundation_id or not db.get(Foundation, data.foundation_id):
            fail(422, "foundation_required")
        if not usable_foundation(db, data.foundation_id):
            fail(422, "inactive_org")
        values["foundation_id"] = data.foundation_id
    if data.role == "school_admin":
        wanted = set(data.limits or [])
        mine = [r.limits for r in ctx.roles if r.role == "school_admin"]
        if mine and not ctx.has("foundation") and all(mine):  # pemberinya sendiri terbatas
            allowed = grantable(ctx, "C")
            wanted = wanted or allowed
            if not wanted <= allowed:
                deny(db, request, ctx, "grant_role")
        values["limits"] = ",".join(sorted(wanted)) or None
    return values


def temporary_password() -> str:
    return secrets.token_urlsafe(9)


def contact(email: str | None, phone: str | None, role: str) -> tuple[str | None, str | None]:
    """Kembalikan email/HP yang sudah dirapikan, atau galat. Siswa tanpa kontak diberi email fiktif."""
    clean_email = clean_phone = None
    if email and email.strip():
        kind, value = security.normalize_identifier(email)
        if kind != "email" or value.count("@") != 1 or " " in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("bad_email")
        clean_email = value
    if phone and phone.strip():
        kind, value = security.normalize_identifier(phone)
        if kind != "phone" or not value or not value.isdigit() or not 8 <= len(value) <= 16:
            raise ValueError("bad_phone")
        clean_phone = value
    if not clean_email and not clean_phone:
        if role != "student":
            raise ValueError("contact_required")
        clean_email = f"siswa-{secrets.token_hex(5)}@siswa.etale.invalid"
    return clean_email, clean_phone


def taken(db: Session, email, phone) -> bool:
    return bool((email and db.scalar(select(User.id).where(User.email == email)))
                or (phone and db.scalar(select(User.id).where(User.phone == phone))))


def add_user(db: Session, name: str, email, phone, values: dict) -> tuple[User, str]:
    password = temporary_password()
    user = User(name=name.strip(), email=email, phone=phone, password_hash=security.hash_password(password),
                must_change_password=True)
    user.roles = [UserRole(**values)]
    db.add(user)
    db.flush()
    return user, password


@router.get("/users")
def list_users(request: Request, q: str = "", role: str = "", status: str = "", school_id: uuid.UUID | None = None,
               sort: str = "name", desc: bool = False, page: int = 1, size: int = 20,
               ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    schools = viewer_scope(db, request, ctx, "list_users")
    if size not in (20, 50, 100) or page < 1:
        fail(422, "invalid_input")
    conditions = []
    if schools != ALL:
        conditions.append(User.id.in_(select(UserRole.user_id).where(UserRole.school_id.in_(schools))))
    if school_id:
        conditions.append(User.id.in_(select(UserRole.user_id).where(UserRole.school_id == school_id)))
    if role:
        conditions.append(User.id.in_(select(UserRole.user_id).where(UserRole.role == role)))
    if status:
        conditions.append(User.status == status)
    term = q.strip()
    hidden = ctx.has("super_admin")
    if term:
        if hidden:  # pencarian nama/kontak akan membocorkan data yang disamarkan
            conditions.append(cast(User.id, String).startswith(term.lower().removeprefix("user-"), autoescape=True)
                              | User.code.icontains(term, autoescape=True))
        else:
            conditions.append(User.code.icontains(term, autoescape=True) | User.name.icontains(term, autoescape=True)
                              | User.email.icontains(term, autoescape=True)
                              | User.phone.contains(term, autoescape=True))
    column = {"name": User.id if hidden else func.lower(User.name), "code": User.code,
              "status": User.status, "created": User.created_at, "updated": User.updated_at}.get(sort)
    if column is None:
        fail(422, "invalid_input")
    total = db.scalar(select(func.count()).select_from(User).where(*conditions))
    rows = db.scalars(select(User).where(*conditions).order_by(column.desc() if desc else column, User.id)
                      .limit(size).offset((page - 1) * size))
    rows = list(rows)
    used = used_users(db, [u.id for u in rows])
    return {"total": total, "page": page, "size": size,
            "items": [{**user_json(db, ctx, u), "in_use": u.id in used} for u in rows]}


@router.get("/users/options")
def grant_options(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    viewer_scope(db, request, ctx, "user_options")
    return {"create": sorted(grantable(ctx, "C"))}


@router.post("/users", status_code=201, dependencies=[Depends(require_csrf)])
def create_user(data: NewUser, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    values = check_grant(db, request, ctx, data)
    try:
        email, phone = contact(data.email, data.phone, data.role)
    except ValueError as e:
        fail(422, str(e))
    if taken(db, email, phone):
        fail(409, "contact_taken")
    user, password = add_user(db, data.name, email, phone, values)
    audit(db, request, "create_user", actor=ctx.user.id, target=user.id, school=values["school_id"],
          detail={"after": {"role": data.role, "status": "active"}})
    db.commit()
    return {**user_json(db, ctx, user), "temporary_password": password, "login": email or phone}


@router.patch("/users/{user_id}", dependencies=[Depends(require_csrf)])
def update_user(user_id: uuid.UUID, data: UserUpdate, request: Request, ctx: Ctx = Depends(context),
                db: Session = Depends(get_db)):
    user = manageable(db, request, ctx, user_id, "update_user")
    before, after = {}, {}
    if data.name and data.name.strip() != user.name:
        before["name"], after["name"] = user.name, data.name.strip()
        user.name = data.name.strip()
    if data.status and data.status != user.status:
        before["status"], after["status"] = user.status, data.status
        user.status = data.status
        if data.status == "inactive":
            revoke_sessions(db, user.id)
    if after:
        audit(db, request, "update_user", actor=ctx.user.id, target=user.id, school=ctx.school_id,
              detail={"before": before, "after": after})
    db.commit()
    return user_json(db, ctx, user)


@router.delete("/users/{user_id}", status_code=204, dependencies=[Depends(require_csrf)])
def delete_user(user_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Hanya akun yang belum pernah dipakai, misalnya salah ketik. Selain itu: nonaktifkan."""
    user = manageable(db, request, ctx, user_id, "delete_user")
    if used_users(db, [user.id]):
        fail(409, "in_use")
    audit(db, request, "delete_user", actor=ctx.user.id, target=user.id, school=ctx.school_id,
          detail={"before": {"code": user.code, "name": user.name}})
    db.delete(user)
    db.commit()


@router.post("/users/{user_id}/roles", dependencies=[Depends(require_csrf)])
def add_role(user_id: uuid.UUID, data: RoleGrant, request: Request, ctx: Ctx = Depends(context),
             db: Session = Depends(get_db)):
    user = manageable(db, request, ctx, user_id, "grant_role", "C")
    values = check_grant(db, request, ctx, data)
    if data.role == "student" and user.has_role("student"):
        fail(409, "student_one_school")
    if any(r.role == values["role"] and r.school_id == values["school_id"]
           and r.foundation_id == values["foundation_id"] for r in user.roles):
        fail(409, "role_exists")
    user.roles.append(UserRole(**values))
    touch(user, ctx.user.id)
    audit(db, request, "grant_role", actor=ctx.user.id, target=user.id, school=values["school_id"],
          detail={"after": {"role": data.role}})
    db.commit()
    return user_json(db, ctx, user)


@router.post("/users/{user_id}/temporary-password", dependencies=[Depends(require_csrf)])
def new_temporary_password(user_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context),
                           db: Session = Depends(get_db)):
    """Untuk akun baru yang belum pernah masuk (kertas password hilang)."""
    user = manageable(db, request, ctx, user_id, "temporary_password")
    if not user.must_change_password:
        fail(409, "already_active")
    password = temporary_password()
    user.password_hash = security.hash_password(password)
    user.failed_count, user.locked_until = 0, None
    revoke_sessions(db, user.id)
    audit(db, request, "temporary_password", actor=ctx.user.id, target=user.id, school=ctx.school_id)
    db.commit()
    return {"temporary_password": password, "login": None if masked(ctx, user) else user.email or user.phone}


def end_classes(db: Session, user_id: uuid.UUID, school_id: uuid.UUID):
    classes = select(SchoolClass.id).where(SchoolClass.school_id == school_id)
    for table in (ClassStudent, ClassTeacher):
        for row in db.scalars(select(table).where(table.user_id == user_id, table.class_id.in_(classes),
                                                  table.ended_at.is_(None))):
            row.ended_at = now()


@router.post("/users/{user_id}/transfer", dependencies=[Depends(require_csrf)])
def transfer_student(user_id: uuid.UUID, data: Transfer, request: Request, ctx: Ctx = Depends(context),
                     db: Session = Depends(get_db)):
    """USR-07: hanya Super Admin atau Foundation yang membawahi kedua sekolah."""
    user = manageable(db, request, ctx, user_id, "transfer_student")
    schools = scope(db, ctx, "users", "U")
    role = next((r for r in user.roles if r.role == "student"), None)
    if not (ctx.has("super_admin") or ctx.has("foundation")) or not role or (
            schools != ALL and data.school_id not in schools):
        deny(db, request, ctx, "transfer_student", target=user_id)
    old, new = role.school_id, data.school_id
    if old == new or not db.get(School, new):
        fail(422, "invalid_input")
    if not usable_school(db, new):
        fail(422, "inactive_org")
    end_classes(db, user.id, old)
    role.school_id = new
    touch(user, ctx.user.id)
    for link in db.scalars(select(ParentChild).where(ParentChild.student_id == user.id)):
        parent = db.get(User, link.parent_id)
        if not any(r.role == "parent" and r.school_id == new for r in parent.roles):
            parent.roles.append(UserRole(role="parent", school_id=new))
    revoke_sessions(db, user.id)
    for school in (old, new):  # kedua sekolah melihatnya di log
        audit(db, request, "transfer_student", actor=ctx.user.id, target=user.id, school=school,
              detail={"before": {"school_id": str(old)}, "after": {"school_id": str(new)}})
    db.commit()
    return user_json(db, ctx, user)


# --- USR-04: orang tua dan anak ---
@router.post("/users/{parent_id}/children", dependencies=[Depends(require_csrf)])
def link_child(parent_id: uuid.UUID, data: Link, request: Request, ctx: Ctx = Depends(context),
               db: Session = Depends(get_db)):
    parent = manageable(db, request, ctx, parent_id, "link_child")
    child = manageable(db, request, ctx, data.student_id, "link_child")
    schools = {r.school_id for r in child.roles if r.role == "student"}
    if not any(r.role == "parent" and r.school_id in schools for r in parent.roles):
        fail(422, "not_same_school")
    if not db.get(ParentChild, (parent.id, child.id)):
        db.add(ParentChild(parent_id=parent.id, student_id=child.id))
        audit(db, request, "link_child", actor=ctx.user.id, target=child.id, school=next(iter(schools)),
              detail={"after": {"parent_id": str(parent.id)}})
    db.commit()
    return {"ok": True}


def latest_consent(db: Session, student_id: uuid.UUID):
    row = db.scalar(select(Consent).where(Consent.student_id == student_id).order_by(Consent.at.desc()).limit(1))
    return {"granted": row.granted, "at": row.at} if row else None


def own_child(db: Session, ctx: Ctx, student_id: uuid.UUID) -> User | None:
    if not ctx.has("parent") or not db.get(ParentChild, (ctx.user.id, student_id)):
        return None
    child = db.get(User, student_id)
    here = any(r.role == "student" and r.school_id == ctx.school_id for r in child.roles)
    return child if here and child.status == "active" else None


@router.get("/children")
def my_children(request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if not ctx.has("parent"):
        deny(db, request, ctx, "list_children")
    ids = db.scalars(select(ParentChild.student_id).where(ParentChild.parent_id == ctx.user.id))
    children = [c for c in (own_child(db, ctx, i) for i in ids) if c]
    return [{"id": str(c.id), "name": c.name, "consent": latest_consent(db, c.id)} for c in children]


# --- SEC-04: persetujuan orang tua ---
@router.get("/users/{student_id}/consent")
def get_consent(student_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    if not own_child(db, ctx, student_id):
        visible(db, request, ctx, student_id, "read_consent")
    return {"consent": latest_consent(db, student_id)}


@router.post("/users/{student_id}/consent", dependencies=[Depends(require_csrf)])
def set_consent(student_id: uuid.UUID, data: ConsentInput, request: Request, ctx: Ctx = Depends(context),
                db: Session = Depends(get_db)):
    """Orang tua untuk anaknya sendiri, atau School Admin yang mencatat formulir persetujuan."""
    child = own_child(db, ctx, student_id)
    if not child:
        if not ctx.has("school_admin"):
            deny(db, request, ctx, "set_consent", target=student_id)
        child = manageable(db, request, ctx, student_id, "set_consent")
        if not child.has_role("student"):
            fail(422, "invalid_input")
    db.add(Consent(student_id=child.id, granted=data.granted, by_id=ctx.user.id))
    audit(db, request, "set_consent", actor=ctx.user.id, target=child.id, school=ctx.school_id,
          detail={"after": {"granted": data.granted}})
    db.commit()
    return {"consent": latest_consent(db, child.id)}


# --- USR-06: import Excel ---
def read_sheet(content: bytes) -> list[dict]:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:  # tolak "zip bomb"
            if sum(i.file_size for i in z.infolist()) > 20_000_000:
                fail(422, "file_too_big")
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        rows = book.worksheets[0].iter_rows(values_only=True)
        header = [str(h or "").strip().lower() for h in next(rows, [])]
        if not {"nama", "role"} <= set(header):
            fail(422, "bad_columns")
        result = []
        for number, row in enumerate(rows, start=2):
            values = {h: "" if v is None else str(v).strip() for h, v in zip(header, row)}
            if any(values.values()):
                result.append({"row": number, **values})
            if len(result) > MAX_IMPORT_ROWS:
                fail(422, "too_many_rows")
        return result
    except (zipfile.BadZipFile, KeyError, ValueError, OSError):
        fail(422, "bad_file")


@router.post("/users/import", dependencies=[Depends(require_csrf)])
def import_users(school_id: uuid.UUID, file: UploadFile, request: Request, ctx: Ctx = Depends(context),
                 db: Session = Depends(get_db)):
    """Kolom: nama, role, email, hp. Baris benar dibuat; baris salah dilaporkan (tanpa memantulkan isinya)."""
    schools = scope(db, ctx, "users", "C")
    if schools is None or (schools != ALL and school_id not in schools) or not db.get(School, school_id):
        deny(db, request, ctx, "import_users", target=school_id)
    if not usable_school(db, school_id):
        fail(422, "inactive_org")
    content = file.file.read(MAX_IMPORT_BYTES + 1)
    if len(content) > MAX_IMPORT_BYTES:
        fail(422, "file_too_big")
    created, errors = [], []
    for row in read_sheet(content):
        role = row.get("role", "").lower()
        name = row.get("nama", "")
        if role not in SCHOOL_ROLES or role not in grantable(ctx, "C"):
            errors.append({"row": row["row"], "error": "role_not_allowed"})
            continue
        if not 2 <= len(name) <= 120:
            errors.append({"row": row["row"], "error": "bad_name"})
            continue
        try:
            email, phone = contact(row.get("email"), row.get("hp"), role)
        except ValueError as e:
            errors.append({"row": row["row"], "error": str(e)})
            continue
        if taken(db, email, phone):
            errors.append({"row": row["row"], "error": "contact_taken"})
            continue
        values = check_grant(db, request, ctx, RoleGrant(role=role, school_id=school_id))
        user, password = add_user(db, name, email, phone, values)
        audit(db, request, "create_user", actor=ctx.user.id, target=user.id, school=school_id,
              detail={"after": {"role": role, "source": "import"}})
        created.append({"row": row["row"], "name": display(ctx, user), "temporary_password": password,
                        "login": None if masked(ctx, user) else email or phone})
    audit(db, request, "import_users", actor=ctx.user.id, school=school_id,
          detail={"after": {"created": len(created), "errors": len(errors)}})
    db.commit()
    return {"created": created, "errors": errors}
