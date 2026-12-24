"""SUB-03, SUB-04, FEE-03: terbitkan tagihan, pembayaran transfer bank, dan bukti bayar."""
import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response, UploadFile
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from .. import billing, clock
from ..db import get_db
from ..deps import audit, fail, require_csrf
from ..models import ParentChild, School, User, now
from ..models_billing import Invoice, Payment
from ..rbac import Ctx, context, deny, foundation_ids, scope
from ..schemas_billing import NewDue, NewPayment, ReasonInput, RunBilling
from .common import change, foundation_names, one, page_ok, platform, school_names, user_names
from .organizations import image_type
from .plans import bank

router = APIRouter(tags=["invoices"])
SAVE = [Depends(require_csrf)]
MAX_PROOF_BYTES = 2 * 1024 * 1024


@router.post("/billing/run", dependencies=SAVE)
def run_billing(data: RunBilling, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Menerbitkan semua tagihan satu bulan. Aman diulang: yang sudah terbit dilewati."""
    platform(db, request, ctx, "subscription", "C", "run_billing")
    month = date.fromisoformat(f"{data.month}-01")
    if not data.preview:
        db.execute(text("SELECT pg_advisory_xact_lock(6100)"))  # dua orang menekan bersamaan diantrikan
    drafts = billing.drafts_for(db, month)
    ready = [d for d in drafts if not d.problem]
    if not data.preview:
        for draft in ready:
            billing.save(db, draft)
        audit(db, request, "run_billing", actor=ctx.user.id,
              detail={"after": {"month": data.month, "invoices": len(ready), "total": sum(d.total for d in ready)}})
        db.commit()
    # Siswa diringkas per sekolah: satu baris per masalah atau per jumlah tagihan yang siap.
    groups: dict[tuple, dict] = {}
    for d in drafts:
        row = groups.setdefault((d.kind, d.holder, d.problem or ""), {"kind": d.kind, "holder": d.holder,
                                                                      "problem": d.problem, "count": 0, "total": 0})
        row["count"] += 1
        row["total"] += d.total if d.problem in (None,) else 0
    return {"month": data.month, "preview": data.preview, "created": len(ready), "total": sum(d.total for d in ready),
            "rows": list(groups.values())}


# --- Siapa melihat tagihan apa ---
def visible(db: Session, ctx: Ctx):
    """Syarat SQL. Orang tua hanya melihat tagihan anaknya (FEE-03)."""
    if ctx.has("super_admin"):
        return True
    rules = []
    schools = scope(db, ctx, "subscription", "R")
    if schools:
        rules.append((Invoice.kind == "license") & Invoice.school_id.in_(schools))
        rules.append((Invoice.kind == "subscription") & Invoice.school_id.in_(schools))
    if ctx.has("foundation"):
        rules.append((Invoice.kind == "subscription") & Invoice.foundation_id.in_(foundation_ids(ctx)))
    if (ctx.has("school_admin") or ctx.has("principal")) and ctx.school_id:  # AD-11: pemantauan pembayaran siswa
        rules.append((Invoice.kind == "student") & (Invoice.school_id == ctx.school_id))
    if ctx.has("parent"):
        children = select(ParentChild.student_id).where(ParentChild.parent_id == ctx.user.id)
        rules.append((Invoice.kind == "student") & Invoice.student_id.in_(children))
    return or_(*rules) if rules else None


def allowed(db: Session, request: Request, ctx: Ctx, action: str, target=None):
    rule = visible(db, ctx)
    if rule is None:
        deny(db, request, ctx, action, target=target)
    return [] if rule is True else [rule]


def headline(db: Session, ctx: Ctx, rows: list[Invoice]) -> list[dict]:
    schools = school_names(db, {r.school_id for r in rows})
    foundations = foundation_names(db, {r.foundation_id for r in rows})
    people = user_names(db, ctx, {r.student_id for r in rows})
    today = clock.today()
    return [{"id": str(r.id), "code": r.code, "kind": r.kind, "period_start": r.period_start, "period_end": r.period_end,
             "name": people.get(r.student_id) or schools.get(r.school_id) or foundations.get(r.foundation_id),
             "school": schools.get(r.school_id), "issued_on": r.issued_on, "due_on": r.due_on, "total": r.total,
             "status": r.status, "days_late": (today - r.due_on).days if r.status == "open" and r.due_on <= today else None,
             "waiting": any(p.status == "pending" for p in r.payments)} for r in rows]


@router.get("/invoices")
def list_invoices(request: Request, kind: Literal["", "subscription", "license", "student"] = "",
                  status: Literal["", "open", "paid", "void", "overdue"] = "", school_id: uuid.UUID | None = None,
                  q: str = "", sort: Literal["code", "due", "total", "period"] = "period", desc: bool = True,
                  page: int = 1, size: int = 20, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    conditions = allowed(db, request, ctx, "list_invoices")
    page_ok(page, size)
    if kind:
        conditions.append(Invoice.kind == kind)
    if status == "overdue":
        conditions += [Invoice.status == "open", Invoice.due_on <= clock.today()]
    elif status:
        conditions.append(Invoice.status == status)
    if school_id:
        conditions.append(Invoice.school_id == school_id)
    if q.strip():
        term = q.strip()
        found = Invoice.code.icontains(term, autoescape=True) | Invoice.school_id.in_(
            select(School.id).where(School.name.icontains(term, autoescape=True)))
        if not ctx.has("super_admin"):  # mencari nama siswa akan membocorkan data yang disamarkan
            found |= Invoice.student_id.in_(select(User.id).where(User.name.icontains(term, autoescape=True)))
        conditions.append(found)
    column = {"code": Invoice.code, "due": Invoice.due_on, "total": Invoice.total, "period": Invoice.period_start}[sort]
    total, amount = db.execute(select(func.count(), func.coalesce(func.sum(Invoice.total), 0)).where(*conditions)).one()
    rows = list(db.scalars(select(Invoice).where(*conditions).order_by(column.desc() if desc else column, Invoice.code)
                           .limit(size).offset((page - 1) * size)))
    return {"total": total, "amount": amount, "page": page, "size": size, "items": headline(db, ctx, rows)}


def one_invoice(db: Session, request: Request, ctx: Ctx, invoice_id: uuid.UUID, action: str) -> Invoice:
    row = db.scalar(select(Invoice).where(Invoice.id == invoice_id, *allowed(db, request, ctx, action, invoice_id)))
    if not row:
        deny(db, request, ctx, action, target=invoice_id)
    return row


def paid_so_far(row: Invoice) -> int:
    return sum(p.amount for p in row.payments if p.status == "verified")


def invoice_json(db: Session, ctx: Ctx, row: Invoice):
    schools = school_names(db, {i.school_id for i in row.items})
    may_check = ctx.has("super_admin")
    return {**headline(db, ctx, [row])[0], "subtotal": row.subtotal, "discount": row.discount, "paid_at": row.paid_at,
            "void_reason": row.void_reason, "paid": paid_so_far(row), "bank": bank(db),
            "items": [{"kind": i.kind, "label": i.label, "school": schools.get(i.school_id), "quantity": i.quantity,
                       "days": i.days, "period_days": i.period_days, "unit_price": i.unit_price, "amount": i.amount}
                      for i in row.items],
            "payments": [{"id": str(p.id), "code": p.code, "amount": p.amount, "paid_on": p.paid_on, "reference": p.reference,
                          "status": p.status, "reject_reason": p.reject_reason, "checked_at": p.checked_at,
                          "has_proof": bool(p.proof_type) and may_check}
                         for p in row.payments if may_check or p.status != "rejected"]}


@router.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    return invoice_json(db, ctx, one_invoice(db, request, ctx, invoice_id, "read_invoice"))


def for_update(db: Session, request: Request, ctx: Ctx, invoice_id: uuid.UUID, action: str) -> Invoice:
    platform(db, request, ctx, "subscription", "U", action, invoice_id)
    return one(db, request, ctx, Invoice, invoice_id, action)


@router.patch("/invoices/{invoice_id}", dependencies=SAVE)
def move_due_date(invoice_id: uuid.UUID, data: NewDue, request: Request, ctx: Ctx = Depends(context),
                  db: Session = Depends(get_db)):
    """Memberi kelonggaran: pembatasan akses dihitung ulang dari tanggal baru."""
    row = for_update(db, request, ctx, invoice_id, "move_due_date")
    if row.status != "open":
        fail(409, "invoice_closed")
    if data.due_on < row.issued_on:
        fail(422, "invalid_input")
    change(db, request, ctx, row, {"due_on": data.due_on}, "move_due_date", school=row.school_id)
    db.commit()
    return invoice_json(db, ctx, row)


@router.post("/invoices/{invoice_id}/void", dependencies=SAVE)
def void_invoice(invoice_id: uuid.UUID, data: ReasonInput, request: Request, ctx: Ctx = Depends(context),
                 db: Session = Depends(get_db)):
    """Batalkan tagihan yang salah. Setelah itu bulan yang sama bisa diterbitkan ulang."""
    row = for_update(db, request, ctx, invoice_id, "void_invoice")
    if row.status != "open" or any(p.status != "rejected" for p in row.payments):
        fail(409, "invoice_has_payment")
    change(db, request, ctx, row, {"status": "void", "void_reason": data.reason.strip()}, "void_invoice", school=row.school_id)
    db.commit()
    return invoice_json(db, ctx, row)


@router.post("/invoices/{invoice_id}/payments", status_code=201, dependencies=SAVE)
def record_payment(invoice_id: uuid.UUID, data: NewPayment, request: Request, ctx: Ctx = Depends(context),
                   db: Session = Depends(get_db)):
    row = for_update(db, request, ctx, invoice_id, "record_payment")
    if row.status != "open":
        fail(409, "invoice_closed")
    if data.paid_on > clock.today():
        fail(422, "future_date")
    if data.amount > row.total - sum(p.amount for p in row.payments if p.status != "rejected"):
        fail(422, "payment_too_big")
    payment = Payment(invoice_id=row.id, **data.model_dump())
    db.add(payment)
    db.flush()
    audit(db, request, "record_payment", actor=ctx.user.id, target=row.id, school=row.school_id,
          detail={"after": {"invoice": row.code, "amount": data.amount, "paid_on": str(data.paid_on)}})
    db.commit()
    db.refresh(row)
    return {**invoice_json(db, ctx, row), "payment_id": str(payment.id)}


def one_payment(db: Session, request: Request, ctx: Ctx, payment_id: uuid.UUID, action: str) -> tuple[Invoice, Payment]:
    platform(db, request, ctx, "subscription", "U", action, payment_id)
    payment = one(db, request, ctx, Payment, payment_id, action, lock=False)
    invoice = db.get(Invoice, payment.invoice_id, with_for_update=True, populate_existing=True)
    db.refresh(payment, with_for_update=True)
    return invoice, payment


@router.post("/payments/{payment_id}/verify", dependencies=SAVE)
def verify_payment(payment_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    """Setelah lunas, pembatasan akses hilang dengan sendirinya."""
    row, payment = one_payment(db, request, ctx, payment_id, "verify_payment")
    if payment.status != "pending" or row.status != "open":
        fail(409, "payment_closed")
    payment.status, payment.checked_at, payment.checked_by = "verified", now(), ctx.user.id
    if paid_so_far(row) >= row.total:
        row.status, row.paid_at = "paid", now()
    audit(db, request, "verify_payment", actor=ctx.user.id, target=row.id, school=row.school_id,
          detail={"after": {"invoice": row.code, "amount": payment.amount, "status": row.status}})
    db.commit()
    return invoice_json(db, ctx, row)


@router.post("/payments/{payment_id}/reject", dependencies=SAVE)
def reject_payment(payment_id: uuid.UUID, data: ReasonInput, request: Request, ctx: Ctx = Depends(context),
                   db: Session = Depends(get_db)):
    row, payment = one_payment(db, request, ctx, payment_id, "reject_payment")
    if payment.status != "pending":
        fail(409, "payment_closed")
    payment.status, payment.reject_reason = "rejected", data.reason.strip()
    payment.checked_at, payment.checked_by = now(), ctx.user.id
    audit(db, request, "reject_payment", actor=ctx.user.id, target=row.id, school=row.school_id,
          detail={"after": {"invoice": row.code, "amount": payment.amount, "reason": payment.reject_reason}})
    db.commit()
    return invoice_json(db, ctx, row)


@router.post("/payments/{payment_id}/proof", dependencies=SAVE)
def upload_proof(payment_id: uuid.UUID, file: UploadFile, request: Request, ctx: Ctx = Depends(context),
                 db: Session = Depends(get_db)):
    row, payment = one_payment(db, request, ctx, payment_id, "upload_proof")
    content = file.file.read(MAX_PROOF_BYTES + 1)
    if len(content) > MAX_PROOF_BYTES:
        fail(422, "certificate_too_big")
    kind = "application/pdf" if content.startswith(b"%PDF-") else image_type(content)
    if not kind:
        fail(422, "bad_certificate")
    payment.proof, payment.proof_type = content, kind
    audit(db, request, "upload_proof", actor=ctx.user.id, target=row.id, school=row.school_id)
    db.commit()
    return invoice_json(db, ctx, row)


@router.get("/payments/{payment_id}/proof")
def get_proof(payment_id: uuid.UUID, request: Request, ctx: Ctx = Depends(context), db: Session = Depends(get_db)):
    platform(db, request, ctx, "subscription", "R", "read_proof", payment_id)
    payment = one(db, request, ctx, Payment, payment_id, "read_proof", lock=False)
    if not payment.proof_type:
        fail(404, "no_proof")
    ending = payment.proof_type.rsplit("/", 1)[1]
    return Response(payment.proof, media_type=payment.proof_type,
                    headers={"Content-Disposition": f'attachment; filename="{payment.code}.{ending}"'})
